from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from . import enrich
from .cache import DiskCache
from .config import Settings
from .fetch import Http, html_to_lines
from .llm import LLM
from .models import Module, ModuleTopic, Resource, SourceRecord
from .sources import Candidate, nptel, ocw, ossu, websearch
from .taxonomy import Taxonomy, load_taxonomy

DOMAIN_DISCIPLINES = {"software": {"106"}, "chemical": {"103"}, "shared": set()}


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def norm_url(u: str) -> str:
    p = urlsplit(u.strip())
    host = p.netloc.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", p.path) or "/"
    return urlunsplit(("https", host, path, "", ""))


class Pipeline:
    def __init__(self, taxonomy_dir: Path, goal_id: str | None, out_dir: Path, sources: set[str], per_skill: int,
                 use_llm: bool, refresh: bool, strict: bool):
        self.tax: Taxonomy = load_taxonomy(taxonomy_dir)
        if goal_id and goal_id not in self.tax.goals:
            raise SystemExit(f"unknown goal {goal_id!r}; goals.json has: {sorted(self.tax.goals)}")
        self.goal_id = goal_id
        self.out_dir = out_dir
        self.sources = sources
        self.per_skill = per_skill
        self.strict = strict
        self.settings = Settings()
        self.cache = DiskCache(self.settings.cache_dir, enabled=not refresh)
        self.http = Http(self.settings, self.cache)
        self.llm = LLM(self.settings, self.cache, enabled=use_llm)
        self.annotator = f"llm:{self.llm.model}" if self.llm.enabled else "heuristic:keyword"
        self.skill_ids = [s.skill_id for s in self.tax.skills_for(goal_id)]
        self.resources: dict[str, Resource] = {}
        self.modules: dict[str, Module] = {}
        self.edges: dict[tuple[str, str], ModuleTopic] = {}
        self.sources_out: dict[str, SourceRecord] = {}
        self.warnings: list[str] = []
        self.dropped: list[str] = []
        if use_llm and not self.llm.enabled:
            log("!! LLM_MODEL / LLM_API_KEY not set: keyword heuristics only")

    # ------------------------------------------------------------------ provenance
    def source_for(self, url: str, params: dict[str, Any] | None = None, doc_type: str | None = None) -> str:
        meta = self.http.meta(url, params)
        sid = "SRC-" + enrich.short_hash(url + (json.dumps(params, sort_keys=True) if params else ""))
        if sid not in self.sources_out:
            ct = meta.get("content_type", "")
            dt = doc_type or ("api_json" if "json" in ct or url.endswith(".json") else "pdf" if "pdf" in ct else "markdown" if url.endswith(".md") else "html")
            self.sources_out[sid] = SourceRecord(source_id=sid, document_type=dt, version_date=meta.get("fetched_at", ""), section=url, sha256=meta.get("sha256", ""))
        return sid

    # ------------------------------------------------------------------ discovery per provider
    def run_nptel(self) -> None:
        courses, disciplines = nptel.load_catalogue(self.http)
        if not courses:
            log("  nptel: catalogue unavailable")
            return
        cat_src = self.source_for(nptel.CATALOGUE_URL)
        text = " ".join(self.tax.skills[s].name for s in self.skill_ids)  # skill names only: topic names are too noisy
        disc_ids = nptel.disciplines_for(text)
        for sid in self.skill_ids:
            disc_ids |= DOMAIN_DISCIPLINES.get(self.tax.skills[sid].domain, set())
        cands = nptel.catalogue_candidates(self.http, courses, disc_ids)
        log(f"  nptel: {len(courses)} courses, {len(cands)} in disciplines {sorted(disciplines.get(d, d) for d in disc_ids)}")
        picks = enrich.select_from_titles(self.llm, self.tax, self.skill_ids, self.goal_id, cands, "nptel_id", "NPTEL", self.per_skill)
        log(f"  nptel: {len(picks)} selected")
        for c, tag in picks:
            outline = nptel.fetch_outline(self.http, c.extra["nptel_id"])
            src = self.source_for(nptel.OUTLINE_URL.format(id=c.extra["nptel_id"])) if outline else cat_src
            res = enrich.build_resource(c, tag, self.tax, src, self.llm.model if self.llm.enabled else None)
            units = []
            if outline:
                noc = bool(outline.get("nocCourse"))
                for u in nptel.chunk_units(nptel.outline_units(outline), noc):
                    yt = next((l["youtube_id"] for l in u["lessons"] if l.get("youtube_id")), None)
                    names = "; ".join(l["name"] for l in u["lessons"])
                    units.append({"text": f"{u['name']}: {names}" if u["name"] else names, "hours": u["hours"],
                                  "url": f"https://www.youtube.com/watch?v={yt}" if yt else None})
                res.total_hours = round(sum(u["hours"] for u in units), 1)
                res.hours_basis = "lesson_count_estimate"
            self._add(res, tag["skill_ids"], units, fixed=True, src=src)

    def run_ocw(self) -> None:
        cands: dict[str, Candidate] = {}
        for sid in self.skill_ids:
            queries = [self.tax.skills[sid].name] + [t.name for t in self.tax.topics_by_skill.get(sid, [])[:2]]
            for q in queries:
                for r in ocw.search(self.http, q, limit=8):
                    c = ocw.to_candidate(r, sid)
                    key = norm_url(c.url)
                    if key in cands:
                        if sid not in cands[key].skill_hints:
                            cands[key].skill_hints.append(sid)
                    else:
                        cands[key] = c
        uniq = ocw.newest_runs(list(cands.values()))
        log(f"  ocw: {len(uniq)} candidate courses (newest run per course number)")
        tagged = enrich.cap_per_skill(enrich.classify(self.llm, self.tax, self.skill_ids, self.goal_id, uniq), self.per_skill)
        log(f"  ocw: {len(tagged)} kept")
        for c, tag in tagged:
            page, lines = ocw.outline_lines(self.http, c.url)
            src = self.source_for(f"{c.url}{page}/data.json") if page else self.source_for(ocw.SEARCH_URL, None, "api_json")
            res = enrich.build_resource(c, tag, self.tax, src, self.llm.model if self.llm.enabled else None)
            units = [{"text": l, "hours": None, "url": None} for l in lines]
            self._add(res, tag["skill_ids"], units, fixed=False, src=src)

    def run_ossu(self) -> None:
        cands = ossu.candidates(self.http)
        log(f"  ossu: {len(cands)} rows in README")
        tagged = enrich.cap_per_skill(enrich.classify(self.llm, self.tax, self.skill_ids, self.goal_id, cands), self.per_skill)
        log(f"  ossu: {len(tagged)} kept")
        src = self.source_for(ossu.README_RAW, None, "markdown")
        for c, tag in tagged:
            res = enrich.build_resource(c, tag, self.tax, src, self.llm.model if self.llm.enabled else None)
            self._add(res, tag["skill_ids"], [], fixed=False, src=src)

    def run_web(self) -> None:
        known = {norm_url(r.url) for r in self.resources.values()}
        cands: list[Candidate] = []
        for sid in self.skill_ids:
            hits = websearch.search(self.tax.skills[sid].name)
            log(f"  web: {len(hits)} hits for {self.tax.skills[sid].name!r}")
            for url, title, snippet in hits[:8]:
                if norm_url(url) in known:
                    continue
                c = websearch.to_candidate(self.http, url, title, snippet, sid)
                if c:
                    cands.append(c)
                    known.add(norm_url(url))
        tagged = enrich.cap_per_skill(enrich.classify(self.llm, self.tax, self.skill_ids, self.goal_id, cands), self.per_skill)
        log(f"  web: {len(tagged)} kept of {len(cands)}")
        for c, tag in tagged:
            src = self.source_for(c.url, None, "html")
            res = enrich.build_resource(c, tag, self.tax, src, self.llm.model if self.llm.enabled else None)
            res.usage_mode = "link_only"  # report §4.9 item 4: web finds are pointers until a person reviews them
            self._add(res, tag["skill_ids"], [], fixed=False, src=src)

    # ------------------------------------------------------------------ assemble
    def _add(self, res: Resource, skill_ids: list[str], units: list[dict[str, Any]], fixed: bool, src: str) -> None:
        key = norm_url(res.url)
        dup = next((r for r in self.resources.values() if norm_url(r.url) == key), None)
        if dup:
            log(f"    = {res.resource_id} duplicates {dup.resource_id}, skipped")
            return
        mods, edges, warns = enrich.build_modules(self.llm, self.tax, res, skill_ids, units, fixed, src, self.annotator)
        self.warnings += warns
        if mods and not edges and self.llm.enabled:
            # an outline we could read but no topic from our taxonomy appears verbatim in it: not a resource for this goal
            self.dropped.append(res.resource_id)
            log(f"    - {res.resource_id:<34} {res.title[:48]:<48} dropped: no verified topic edge")
            return
        if not mods:
            res.usage_mode = "link_only"  # report §4.9 item 3: no outline -> pointer only
        elif res.total_hours <= 0 or res.hours_basis == "llm_estimate":
            res.total_hours = round(sum(m.hours for m in mods), 1)
            res.hours_basis = mods[0].hours_basis
        self.resources[res.resource_id] = res
        for m in mods:
            self.modules[m.module_id] = m
        for e in edges:
            self.edges[(e.module_id, e.topic_id)] = e
        tagged_topics = {e.topic_id for e in edges}
        log(f"    + {res.resource_id:<34} {res.title[:48]:<48} {len(mods):>3} modules {len(tagged_topics):>3} topics {res.total_hours:>6}h {res.usage_mode} {res.licence_id}")

    # ------------------------------------------------------------------ output
    def run(self) -> dict[str, Any]:
        log(f"taxonomy: {self.tax.path}  goal: {self.goal_id or 'all skills'}  llm: {self.llm.model if self.llm.enabled else 'off'}  sources: {sorted(self.sources)}")
        log(f"skills ({len(self.skill_ids)}): " + ", ".join(self.skill_ids))
        if "nptel" in self.sources:
            log("[nptel]"); self.run_nptel()
        if "ocw" in self.sources:
            log("[mit ocw]"); self.run_ocw()
        if "ossu" in self.sources:
            log("[ossu]"); self.run_ossu()
        if "web" in self.sources:
            log("[web]"); self.run_web()
        report = self.write()
        return report

    def write(self) -> dict[str, Any]:
        cat = self.out_dir / "catalogue"
        prov = self.out_dir / "provenance"
        cat.mkdir(parents=True, exist_ok=True)
        prov.mkdir(parents=True, exist_ok=True)
        # merge with what is already on disk (resources are goal-independent; a second goal adds rows)
        res_rows = _merge(cat / "resources.csv", "resource_id", [r.model_dump(mode="json") for r in self.resources.values()])
        mod_rows = _merge(cat / "modules.csv", "module_id", [_enc(m.model_dump(mode="json")) for m in self.modules.values()],
                          drop_where=lambda row: row.get("resource_id") in self.resources)
        edge_rows = _merge(cat / "module_topics.csv", ("module_id", "topic_id"), [e.model_dump(mode="json") for e in self.edges.values()],
                           drop_where=lambda row: row.get("module_id", "").rsplit("-m", 1)[0] in self.resources)
        src_rows = _merge(prov / "sources.csv", "source_id", [s.model_dump(mode="json") for s in self.sources_out.values()])
        lic_rows = [l.model_dump(mode="json") for l in self.tax.licences.values()]
        _write_csv(cat / "resources.csv", res_rows, list(Resource.model_fields))
        _write_csv(cat / "modules.csv", mod_rows, list(Module.model_fields))
        _write_csv(cat / "module_topics.csv", edge_rows, list(ModuleTopic.model_fields))
        _write_csv(cat / "licences.csv", lic_rows, ["licence_id", "name", "url", "quoted_wording", "checked_on", "usage_mode"])
        _write_csv(prov / "sources.csv", src_rows, list(SourceRecord.model_fields))

        checks = self.validate(res_rows, mod_rows, edge_rows)
        covered = {self.tax.topics[e["topic_id"]].skill_id for e in edge_rows if e["topic_id"] in self.tax.topics}
        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "taxonomy": str(self.tax.path), "goal": self.goal_id, "llm_model": self.llm.model if self.llm.enabled else None,
            "sources": sorted(self.sources), "per_skill": self.per_skill,
            "this_run": {"resources": len(self.resources), "modules": len(self.modules), "topic_edges": len(self.edges),
                         "llm_calls": self.llm.calls, "llm_cache_hits": self.llm.cache_hits},
            "on_disk": {"resources": len(res_rows), "modules": len(mod_rows), "topic_edges": len(edge_rows), "sources": len(src_rows)},
            "by_provider": {p: sum(r["provider"] == p for r in res_rows) for p in ("nptel", "mit_ocw", "ossu", "web")},
            "by_usage_mode": {u: sum(r["usage_mode"] == u for r in res_rows) for u in ("adapt", "describe", "link_only")},
            "skills_in_scope_without_topic_edges": sorted(set(self.skill_ids) - covered),
            "dropped_no_topic_edge": self.dropped,
            "checks": checks, "warnings": self.warnings[:200],
        }
        (self.out_dir / "crawl-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf-8")
        return report

    def validate(self, res_rows, mod_rows, edge_rows) -> dict[str, Any]:
        unknown_lic = [r["resource_id"] for r in res_rows if r["licence_id"] == "unknown"]
        bad_hours = [m["module_id"] for m in mod_rows if not (0.5 <= float(m["hours"]) <= 3.5)]
        unknown_topics = [e["topic_id"] for e in edge_rows if e["topic_id"] not in self.tax.topics]
        no_modules = [r["resource_id"] for r in res_rows if r["usage_mode"] != "link_only" and not any(m["resource_id"] == r["resource_id"] for m in mod_rows)]
        mod_ids = {m["module_id"] for m in mod_rows}
        orphan_edges = [f"{e['module_id']}:{e['topic_id']}" for e in edge_rows if e["module_id"] not in mod_ids]
        untagged_modules = [m["module_id"] for m in mod_rows if not any(e["module_id"] == m["module_id"] for e in edge_rows)]
        dup_urls = len(res_rows) - len({norm_url(r["url"]) for r in res_rows})
        checks = {
            "unknown_licence": unknown_lic, "module_hours_outside_0.5_3.5": bad_hours, "unknown_topic_ids": unknown_topics,
            "schedulable_resources_without_modules": no_modules, "orphan_topic_edges": orphan_edges,
            "modules_without_topic_edges": untagged_modules, "duplicate_urls": dup_urls,
        }
        failures = [k for k, v in checks.items() if (v if isinstance(v, int) else len(v))]
        checks["strict_failures"] = failures
        return checks


# ----------------------------------------------------------------------------- csv helpers

def _enc(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v) for k, v in row.items()}


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _merge(path: Path, key, new_rows: list[dict[str, Any]], drop_where=None) -> list[dict[str, Any]]:
    """Existing rows stay unless replaced by id (or dropped by predicate, used to clear a re-crawled resource's modules)."""
    keyf = (lambda r: r[key]) if isinstance(key, str) else (lambda r: tuple(r[k] for k in key))
    merged: dict[Any, dict[str, Any]] = {}
    for r in _read_csv(path):
        if drop_where and drop_where(r):
            continue
        merged[keyf(r)] = r
    for r in new_rows:
        merged[keyf(r)] = r
    return list(merged.values())


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(r.get(k)) for k in fields})


def _cell(v: Any) -> Any:
    """CSV cells are single-line: line breaks inside a value break naive readers and diff tools."""
    if v is None:
        return ""
    if isinstance(v, str):
        return re.sub(r"[ \t]*[\r\n]+[ \t]*", " ", v).strip()
    return v
