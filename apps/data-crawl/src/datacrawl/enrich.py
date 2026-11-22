"""Turn raw candidates into catalogue rows.

Split of labour (report §4.5 "tag one primitive and derive the rest", §4.9):
  code  : ids, urls, provider, licence id, usage mode, hours from lesson counts, module boundaries for NPTEL,
          substring check on every quoted span, enum validation, provenance.
  LLM   : pick relevant courses from a title list, draft module descriptors (objectives, key terms, abstract),
          propose module-to-topic edges FROM THE CLOSED TOPIC LIST with a quoted span, estimate hours only
          where no source gives them.
Nothing the LLM says is stored without passing a code check, and every row stays needs_review until a person signs it.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any

from .config import KINDS
from .llm import LLM
from .models import Module, ModuleTopic, Resource
from .sources import Candidate
from .taxonomy import PROVIDER_LICENCE, Taxonomy, licence_id_for

RELEVANCE_MIN = 0.6   # model-assigned 0..1; below this a candidate is dropped before any fetch

SYSTEM = (
    "You are a careful curriculum data curator for an Indian engineering institute's learning-buddy product. "
    "You use only the information given. You never invent URLs, topic ids or skill ids: choose only from the lists provided. "
    "Levels: 1 aware (recognises terms), 2 apply (solves standard problems), 3 analyse (unfamiliar or timed problems), 4 create (designs and defends). "
    "You answer with a single JSON object and nothing else."
)

SELECT_PROMPT = """Skills we need (id: name):
{skills}

Below are course titles from {provider} (one per line as `id | title | institute`). Pick every course that clearly teaches one or more of the skills at university level.
Skip courses that are off-topic, too specialised, research seminars, or weaker duplicates of another match for the same skill. Prefer at most {per_skill} courses per skill.

{courses}

Return: {{"matches": [{{"id": "<course id>", "skill_ids": ["..."], "relevance": 0.0-1.0, "why": "short"}}]}}"""

CLASSIFY_PROMPT = """Skills we need (id: name):
{skills}

Classify each candidate learning resource below. For each one decide:
- relevant: does it genuinely teach one of the skills? A page that merely lists or sells resources, a forum, a store, a paid course landing page, or a listicle is NOT relevant.
- relevance: 0.0-1.0, how directly and completely it teaches those skills at university level (1.0 = a full course on exactly this skill)
- skill_ids: the skills it teaches (from the list only)
- kind: one of {kinds}
- language: ISO code, usually "en"
- total_hours: hours for a student to work through it; copy the hours_hint if present, otherwise estimate
- licence_text: the licence EXACTLY as it appears in the text given (copy the wording verbatim), or "" if none is stated
- description: one or two sentences in your own words saying what it covers and for whom (never copy the text)

Candidates:
{candidates}

Return: {{"items": [{{"idx": <int>, "relevant": true|false, "relevance": 0.0-1.0, "skill_ids": ["..."], "kind": "...", "language": "en", "total_hours": <number>, "licence_text": "...", "description": "..."}}]}}"""

MODULES_PROMPT = """Resource: "{title}" ({provider}). It was tagged with skills: {skill_names}.

Topics you may tag (id | name | nominal level). Use ONLY these ids:
{topics}

Source outline, one unit per line as `[index] text` {hours_note}:
{outline}

{grouping_rule}

For every module give:
- units: the unit indices it covers (in order)
- title: short and descriptive, in your own words (not "Week 3")
- hours: {hours_rule}
- level: 1-4, the level a student reaches after it
- objectives: 2 to 4 short "can ..." statements in your own words
- key_terms: 3 to 8 terms
- abstract: one to three sentences in your own words describing what the module covers (describe, never reproduce)
- topics: the topics it covers, each with level_reached (1-4) and quoted_span = a short phrase COPIED VERBATIM from the unit text that justifies the tag. A topic with no verbatim span must be omitted.

Also give resource_description: one or two sentences in your own words on what the whole resource covers and who it suits.

Return: {{"resource_description": "...", "modules": [{{"units": [0], "title": "...", "hours": 2.5, "level": 2, "objectives": ["..."], "key_terms": ["..."], "abstract": "...", "topics": [{{"topic_id": "...", "level_reached": 2, "quoted_span": "..."}}]}}]}}"""


def slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:n].rstrip("-") or "x"


def short_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def skills_block(tax: Taxonomy, skill_ids: list[str], goal_id: str | None) -> str:
    lines = []
    for sid in skill_ids:
        s = tax.skills[sid]
        gs = tax.goal_skill(goal_id, sid)
        tail = f"  [{gs.priority}, target level {gs.target_level}]" if gs else ""
        lines.append(f"{s.skill_id}: {s.name}{tail}")
    return "\n".join(lines)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def span_ok(span: str, text: str) -> bool:
    span = _norm(span)
    return 3 <= len(span) <= 200 and span in _norm(text)


def _lvl(v: Any, default: int) -> int:
    try:
        return min(4, max(1, int(v)))
    except (TypeError, ValueError):
        return default


def keyword_match(text: str, tax: Taxonomy, skill_ids: list[str]) -> list[str]:
    t = text.lower()
    hits = []
    for sid in skill_ids:
        s = tax.skills[sid]
        terms = [s.name.lower()] + [tp.name.lower() for tp in tax.topics_by_skill.get(sid, [])]
        if any(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", t) for term in terms if term):
            hits.append(sid)
    return hits


# ----------------------------------------------------------------------------- selection / classification

def select_from_titles(llm: LLM, tax: Taxonomy, skill_ids: list[str], goal_id: str | None, cands: list[Candidate], id_key: str, provider_label: str, per_skill: int, batch: int = 150) -> list[tuple[Candidate, dict[str, Any]]]:
    """Closed-list selection over a big title list (NPTEL). Returns (candidate, {skill_ids, relevance})."""
    if not llm.enabled:
        picks = [(c, {"skill_ids": ids, "relevance": 0.5}) for c in cands if (ids := keyword_match(c.title, tax, skill_ids))]
        return cap_per_skill(picks, per_skill)
    by_id = {c.extra[id_key]: c for c in cands}
    picks: list[tuple[Candidate, dict[str, Any]]] = []
    ordered = sorted(cands, key=lambda c: c.title)
    for i in range(0, len(ordered), batch):
        lines = "\n".join(f"{c.extra[id_key]} | {c.title} | {c.institution or ''}" for c in ordered[i : i + batch])
        data = llm.json("select", SYSTEM, SELECT_PROMPT.format(skills=skills_block(tax, skill_ids, goal_id), provider=provider_label, courses=lines, per_skill=per_skill))
        for m in data.get("matches", []):
            c = by_id.get(str(m.get("id")))
            if not c:
                continue
            sk = [s for s in m.get("skill_ids", []) if s in skill_ids]
            if sk and float(m.get("relevance", 0) or 0) >= RELEVANCE_MIN:
                picks.append((c, {"skill_ids": sk, "relevance": float(m.get("relevance", 0))}))
    return cap_per_skill(picks, per_skill)


def cap_per_skill(picks: list[tuple[Candidate, dict[str, Any]]], per_skill: int) -> list[tuple[Candidate, dict[str, Any]]]:
    picks.sort(key=lambda p: (-p[1].get("relevance", 0), -len(p[1]["skill_ids"])))
    count: dict[str, int] = {}
    kept = []
    for c, tag in picks:
        keep_for = [s for s in tag["skill_ids"] if count.get(s, 0) < per_skill]
        if keep_for:
            for s in keep_for:
                count[s] = count.get(s, 0) + 1
            tag["skill_ids"] = keep_for
            kept.append((c, tag))
    return kept


def classify(llm: LLM, tax: Taxonomy, skill_ids: list[str], goal_id: str | None, cands: list[Candidate], batch: int = 12) -> list[tuple[Candidate, dict[str, Any]]]:
    """Generic classification for OCW / OSSU / web candidates."""
    if not cands:
        return []
    if not llm.enabled:
        out = []
        for c in cands:
            kw = keyword_match(f"{c.title} {c.description[:300]}", tax, skill_ids)
            ids = [h for h in c.skill_hints if h in kw] if c.skill_hints else kw
            if ids:
                out.append((c, {"skill_ids": ids, "relevance": 0.5, "kind": c.kind_hint or "notes", "language": "en",
                                "total_hours": c.hours_hint or 20.0, "licence_text": "", "description": ""}))
        return out
    out = []
    for i in range(0, len(cands), batch):
        chunk = cands[i : i + batch]
        lines = []
        for idx, c in enumerate(chunk):
            hint = f" hours_hint={c.hours_hint:.0f}" if c.hours_hint else ""
            lines.append(f"[{idx}] {c.title} | {c.provider} | {c.url}{hint}\n    {c.description[:800]}")
        data = llm.json("classify", SYSTEM, CLASSIFY_PROMPT.format(skills=skills_block(tax, skill_ids, goal_id), kinds=list(KINDS), candidates="\n".join(lines)))
        for item in data.get("items", []):
            try:
                idx = int(item["idx"])
            except (KeyError, ValueError, TypeError):
                continue
            if 0 <= idx < len(chunk) and item.get("relevant"):
                sks = [s for s in item.get("skill_ids", []) if s in skill_ids]
                if sks:
                    item["skill_ids"] = sks
                    try:
                        item["relevance"] = float(item.get("relevance", 0.7) or 0.0)
                    except (TypeError, ValueError):
                        item["relevance"] = 0.7
                    if item["relevance"] < RELEVANCE_MIN:
                        continue
                    # a licence quote must actually appear in what we showed the model
                    lt = str(item.get("licence_text") or "")
                    if lt and _norm(lt) not in _norm(chunk[idx].description + " " + chunk[idx].title):
                        item["licence_text"] = ""
                    out.append((chunk[idx], item))
    return out


# ----------------------------------------------------------------------------- resources

def resource_id(c: Candidate) -> str:
    if c.provider == "nptel":
        return f"nptel-{c.extra['nptel_id']}"
    if c.provider == "mit_ocw":
        return "ocw-" + slug((c.extra.get("readable_id") or c.url.rstrip("/").rsplit("/", 1)[-1]).replace("+", "-"))
    if c.provider == "ossu":
        return "ossu-" + slug(c.title)
    return "web-" + short_hash(c.url)


def build_resource(c: Candidate, tag: dict[str, Any], tax: Taxonomy, source_id: str, llm_model: str | None) -> Resource:
    kind = tag.get("kind") or c.kind_hint or "notes"
    if c.provider in PROVIDER_LICENCE:
        lid = PROVIDER_LICENCE[c.provider]
    else:
        lid = licence_id_for(tag.get("licence_text") or c.licence, tax.licences)
    usage = tax.usage_mode(lid)
    if c.extra.get("gated"):
        usage = "link_only"
    hours = float(tag.get("total_hours") or c.hours_hint or 0.0)
    basis = c.extra.get("hours_basis") or ("source_stated" if c.hours_hint else "llm_estimate")
    desc = (tag.get("description") or "").strip() or (c.description[:300] if c.provider in ("nptel", "mit_ocw") else "")
    return Resource(
        resource_id=resource_id(c), title=c.title[:200], provider=c.provider, url=c.url,
        kind=kind if kind in KINDS else "notes", language=str(tag.get("language") or "en")[:8],
        licence_id=lid, usage_mode=usage, credit_eligible=c.credit_eligible, source_id=source_id,
        institution=c.institution or "", instructors="; ".join(c.instructors), description=desc[:600],
        total_hours=round(hours, 1), hours_basis=basis, fetched_at=date.today(),
        needs_review=True, discovery=c.discovery + (f" llm:{llm_model}" if llm_model else " heuristic"),
    )


# ----------------------------------------------------------------------------- modules and topic edges

def build_modules(llm: LLM, tax: Taxonomy, res: Resource, skill_ids: list[str], units: list[dict[str, Any]], fixed: bool,
                  source_id: str, annotator: str) -> tuple[list[Module], list[ModuleTopic], list[str]]:
    """units: [{text, hours|None, url|None}] in source order.
    fixed=True (NPTEL): module boundaries are the units, hours are code estimates; the LLM only describes and tags.
    fixed=False (OCW): the LLM groups lines into 1-3 hour modules and estimates hours.
    Returns (modules, edges, warnings)."""
    if not units:
        return [], [], []
    topics = [t for sid in skill_ids for t in tax.topics_by_skill.get(sid, [])]
    warnings: list[str] = []

    if llm.enabled:
        hours_note = "(hours per unit are given and fixed)" if fixed else "(no hours given)"
        grouping_rule = ("Keep exactly one module per unit, in order; do not merge or split units." if fixed
                         else "Group consecutive units into modules of about 1 to 3 hours of study each (merge short sessions, split none). Every unit index must appear in exactly one module.")
        hours_rule = "copy the unit's given hours" if fixed else "your estimate in hours, 1 to 3"
        shown = "\n".join(f"[{i}] {u['text'][:300]}" + (f"  (~{u['hours']}h)" if fixed and u.get("hours") else "") for i, u in enumerate(units))
        data = llm.json("modules", SYSTEM, MODULES_PROMPT.format(
            title=res.title, provider=res.provider, skill_names=", ".join(tax.skills[s].name for s in skill_ids),
            topics="\n".join(f"{t.topic_id} | {t.name} | {t.level}" for t in topics) or "(none)",
            hours_note=hours_note, outline=shown[:12000], grouping_rule=grouping_rule, hours_rule=hours_rule))
        raw_mods = [m for m in data.get("modules", []) if isinstance(m, dict)]
        if not res.description and data.get("resource_description"):
            res.description = str(data["resource_description"])[:600]
    else:
        raw_mods = []

    # ---- establish module boundaries
    groups: list[tuple[list[int], dict[str, Any]]] = []
    if fixed:
        by_unit: dict[int, dict[str, Any]] = {}
        for m in raw_mods:
            for u in m.get("units", []) or []:
                try:
                    by_unit.setdefault(int(u), m)
                except (TypeError, ValueError):
                    pass
        groups = [([i], by_unit.get(i, {})) for i in range(len(units))]
    else:
        seen: set[int] = set()
        for m in raw_mods:
            idxs = []
            for u in m.get("units", []) or []:
                try:
                    iu = int(u)
                except (TypeError, ValueError):
                    continue
                if 0 <= iu < len(units) and iu not in seen:
                    seen.add(iu)
                    idxs.append(iu)
            if idxs:
                groups.append((sorted(idxs), m))
        leftover = [i for i in range(len(units)) if i not in seen]
        if leftover:  # units the model forgot: one module per ~2 lines so nothing is silently dropped
            for i in range(0, len(leftover), 2):
                groups.append((leftover[i : i + 2], {}))
            warnings.append(f"{res.resource_id}: {len(leftover)} outline lines not grouped by the model, added as fallback modules")
        groups.sort(key=lambda g: g[0][0])

    modules: list[Module] = []
    edges: list[ModuleTopic] = []
    topic_ids = {t.topic_id for t in topics}
    for pos, (idxs, m) in enumerate(groups, start=1):
        text = " ".join(units[i]["text"] for i in idxs)
        if fixed:
            hours = float(units[idxs[0]].get("hours") or 1.0)
            basis = "lesson_count_estimate"
        else:
            try:
                hours = round(min(3.0, max(1.0, float(m.get("hours", 2.0)))), 1)
            except (TypeError, ValueError):
                hours = 2.0
            basis = "llm_estimate"
        title = str(m.get("title") or "").strip()[:160] or units[idxs[0]]["text"][:120]
        mid = f"{res.resource_id}-m{pos:02d}"
        objectives = [str(o)[:200] for o in (m.get("objectives") or []) if str(o).strip()][:4]
        key_terms = [str(k)[:60] for k in (m.get("key_terms") or []) if str(k).strip()][:8]
        modules.append(Module(
            module_id=mid, resource_id=res.resource_id, position=pos, title=title, hours=hours, hours_basis=basis,
            level=_lvl(m.get("level"), 2), objectives=objectives, key_terms=key_terms, abstract=str(m.get("abstract") or "")[:600],
            url=next((units[i].get("url") for i in idxs if units[i].get("url")), "") or res.url, source_id=source_id, descriptor_status="draft"))
        # ---- topic edges: closed list + verbatim span, or nothing
        proposed = m.get("topics") or []
        if not proposed and not llm.enabled:  # heuristic: topic name appears in the unit text
            proposed = [{"topic_id": t.topic_id, "level_reached": t.level, "quoted_span": t.name} for t in topics if _norm(t.name) in _norm(text)]
        seen_t: set[str] = set()
        for e in proposed:
            if not isinstance(e, dict):
                continue
            tid = str(e.get("topic_id") or "")
            span = str(e.get("quoted_span") or "")
            if tid not in topic_ids or tid in seen_t:
                if tid and tid not in topic_ids:
                    warnings.append(f"{mid}: invented topic id {tid!r} dropped")
                continue
            if not span_ok(span, text):
                warnings.append(f"{mid}: span for {tid} not found verbatim, edge dropped")
                continue
            seen_t.add(tid)
            edges.append(ModuleTopic(module_id=mid, topic_id=tid, level_reached=_lvl(e.get("level_reached"), tax.topics[tid].level),
                                     quoted_span=span[:200], status="proposed", annotators=annotator))
    return modules, edges, warnings


def dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
