"""Every figure in the data quality report that can be worked out from this repository.

Usage (from the repo root):  apps/api/.venv/bin/python scripts/audit/figures.py
Writes scripts/audit/output/figures.json and prints a short summary. Results whose inputs are not in the
repository (official documents, the 5 Dec link check, the review samples) are read from scripts/audit/recorded.json.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
KB = DATA / "knowledge_base"
SEED = DATA / "seed" / "public"
HERE = Path(__file__).resolve().parent
DOMAINS = ["aiml", "cbf", "chemical", "core", "sde"]
GOAL_DOMAINS = ["aiml", "sde", "chemical", "cbf"]


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f, skipinitialspace=True)]


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def wilson(k: int, n: int, z: float = 1.959964) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (mid - half), 1), round(100 * (mid + half), 1)]


def snapshot() -> dict:
    """SHA-256 over every file's path and bytes, in path order."""
    h = hashlib.sha256()
    files = sorted(p for p in KB.rglob("*") if p.is_file())
    for p in files:
        h.update(p.relative_to(KB).as_posix().encode() + b"\0")
        h.update(p.read_bytes())
    return {"files": len(files), "sha256": h.hexdigest()}


def startup() -> dict:
    src = (ROOT / "apps/api/src/api/roadmap/kb.py").read_text()
    codes = sorted(set(re.findall(r'"((?:BAD|UNKNOWN|DUPLICATE|NO|PREREQ|COURSE|IMPORTANCE)_[A-Z_]+)"', src)))
    sys.path.insert(0, str(ROOT / "apps/api/src"))
    try:
        from api.roadmap.kb import load_kb  # noqa: PLC0415

        load_kb(KB)
        result = "loaded, 0 errors"
    except Exception as e:  # noqa: BLE001 - the report states whatever stopped it
        result = f"{type(e).__name__}: {e}"
    return {"error_codes": codes, "result": result}


def catalogue() -> dict:
    courses = rows(KB / "courses.csv")
    ids = {c["course_id"] for c in courses}
    ltp_ok = 0
    for c in courses:
        lec, tut, prac = map(int, c["ltp"].split("-"))
        ltp_ok += 3 * lec + 2 * tut + prac == int(c["credits"])
    slots = {c["course_id"] for c in courses if c["kind"] == "slot"}
    oe = json.loads((KB / "open_electives.json").read_text())["courses"]
    minors = json.loads((KB / "minors.json").read_text())
    refs = [s for c in courses if c["kind"] == "option" for s in c["slots"].split(";") if s]
    refs += [s for c in oe for s in c.get("slots", [])]
    links = json.loads((KB / "course_links.json").read_text())["prerequisites"]
    ids |= {c["course_id"] for c in oe} | {c["course_id"] for c in minors["courses"]}
    ct = rows(KB / "course_topics.csv")
    taught = [c for c in courses if c["kind"] != "slot"]
    other_dept = oe + minors["courses"]
    return {
        "rows": len(courses),
        "ltp_formula_ok": ltp_ok,
        "slot_references": len(refs),
        "slot_references_ok": sum(1 for s in refs if s in slots),
        "course_prerequisites": {"courses": len(links), "edges": sum(len(v) for v in links.values()),
                                 "resolve": sum(1 for k, v in links.items() for x in v if k in ids and x in ids)},
        "course_topics": {"rows": len(ct), "status": dict(collections.Counter(r["status"] for r in ct)),
                          "taught_courses": len(taught), "mapped": len({r["course_id"] for r in ct} & {c["course_id"] for c in taught})},
        "other_department_courses": len(other_dept),
        "with_department": sum(1 for c in other_dept if c.get("department")),
    }


def calendar(recorded: dict) -> dict:
    cal = json.loads((KB / "calendar.json").read_text())
    terms = cal["terms"]
    d = date.fromisoformat
    order_errors = 0
    for t in terms:
        seq = [t["teaching_start"], t["midsem"][0], t["midsem"][1], t["teaching_end"], t["endsem"][0], t["endsem"][1]]
        order_errors += any(d(a) > d(b) for a, b in zip(seq, seq[1:]))
    spans = sorted((d(t["registration"][0]), d(t["endsem"][1])) for t in terms)
    overlaps = sum(1 for a, b in zip(spans, spans[1:]) if b[0] <= a[1])
    years = {d(t["teaching_start"]).year for t in terms} | {d(t["endsem"][1]).year for t in terms}
    hol = cal.get("holidays", [])
    hol_dates = [d(h["date"] if isinstance(h, dict) else h[0] if isinstance(h, list) else h) for h in hol]
    # the 2026-odd term against the published 2026-27 calendar
    pub = recorded["official_calendar"]
    seed = next(t for t in terms if t["term_id"] == pub["term_id"])
    fields = {"teaching_start": (seed["teaching_start"], pub["teaching_start"]),
              "midsem_start": (seed["midsem"][0], pub["midsem"][0]), "midsem_end": (seed["midsem"][1], pub["midsem"][1]),
              "endsem_start": (seed["endsem"][0], pub["endsem"][0]), "endsem_end": (seed["endsem"][1], pub["endsem"][1])}
    early = {k: (d(p) - d(s)).days for k, (s, p) in fields.items()}
    return {
        "terms": len(terms), "holidays": len(hol), "order_errors": order_errors, "overlaps": overlaps,
        "holidays_inside_calendar_years": sum(1 for x in hol_dates if x.year in years),
        "status_mentions_2026_27_source": "2026-27" in (cal.get("source") or ""),
        "latest_collected": "2025-26" if "2025-26 is the latest calendar collected" in cal["status"] else "see status",
        "2026_odd_vs_published_days_early": early,
    }


def skill_graph() -> dict:
    topics = {d: rows(KB / f"domains/{d}/topics.csv") for d in DOMAINS}
    modules = [m for d in DOMAINS for m in rows(KB / f"domains/{d}/modules.csv")]
    prereq = [r for d in DOMAINS if (KB / f"domains/{d}/prerequisites.csv").exists() for r in rows(KB / f"domains/{d}/prerequisites.csv")]
    all_topics = {t["topic_id"] for d in DOMAINS for t in topics[d]}
    goal_topics = cite = 0
    status = {}
    for d in GOAL_DOMAINS:
        g = json.loads((KB / f"domains/{d}/goals.json").read_text())
        status[d] = g["status"].split(":")[0]
        for goal in g["goals"]:
            goal_topics += len(goal["topics"])
            cite += sum(1 for v in goal["topics"].values() if str(v.get("source", "")).startswith("http"))
    return {"topics": len(all_topics), "modules": len(modules), "prerequisites": len(prereq),
            "topics_with_modules": len(all_topics & {m["topic_id"] for m in modules}),
            "goal_topic_entries": goal_topics, "goal_topics_citing_url": cite, "goals_status": status}


def resources_and_questions(sources: list[dict]) -> dict:
    topics = {d: {t["topic_id"] for t in rows(KB / f"domains/{d}/topics.csv")} for d in DOMAINS}
    res = [r for d in DOMAINS for r in rows(KB / f"domains/{d}/resources.csv")]
    url_topics = {r["topic_id"] for r in res if r["url"]}
    urls = [r["url"] for r in res if r["url"]]
    source_urls = {s["source_url"] for s in sources}
    qs = [q for p in sorted((KB / "questions").glob("*.jsonl")) for q in jsonl(p)]
    interview = sum(len(jsonl(p)) for p in (KB / "questions/interview").glob("*.jsonl"))
    mcq = collections.Counter(q["topic_id"] for q in qs if q["kind"] == "mcq")
    deep = {q["topic_id"] for q in qs if q["kind"] in ("written", "practical")}
    coverage = {}
    for d in DOMAINS + ["all"]:
        t = set().union(*topics.values()) if d == "all" else topics[d]
        three = {x for x in t if mcq[x] >= 3}
        coverage[d] = {"topics": len(t), "with_url_resource": len(t & url_topics), "three_mcq": len(three),
                       "written_or_hands_on": len(t & deep), "fully_checkable": len(three & deep)}
    goals = []
    for d in GOAL_DOMAINS:
        for goal in json.loads((KB / f"domains/{d}/goals.json").read_text())["goals"]:
            must = [t for t, v in goal["topics"].items() if v.get("importance") == "MUST"]
            goals.append({"domain": d, "goal": goal["name"], "must": len(must),
                          "with_url_resource": sum(1 for t in must if t in url_topics), "three_mcq": sum(1 for t in must if mcq[t] >= 3)})
    # where each question comes from
    by_id = {s["source_id"]: s for s in sources}
    origin = collections.Counter()
    local_status = collections.Counter()
    local_licence = collections.Counter()
    for q in qs:
        s = q.get("sources") or []
        if not s:
            origin["no_source_note"] += 1
        elif all(isinstance(x, str) for x in s):
            origin["original"] += 1
        elif any(str(x.get("url", "")).startswith("http") and x.get("licence") for x in s):
            origin["open_source_url_and_licence"] += 1
        else:
            origin["local_copy_of_catalogued_source"] += 1
            unit = by_id.get(s[0].get("unit", ""))
            local_status[unit["reuse_status"] if unit else "not in sources.csv"] += 1
            if unit:
                local_licence[unit["licence"]] += 1
    # structure: an MCQ has 3+ options with distinct ids and texts, its key among them and an explanation; a written
    # item has checks and three marked examples; a hands-on item has a rubric
    def well_formed(q: dict) -> bool:
        if q["kind"] == "mcq":
            opts = q.get("options") or []
            ans = q.get("answer") or {}
            return (len(opts) >= 3 and len({o["id"] for o in opts}) == len(opts) and len({o["text"].strip() for o in opts}) == len(opts)
                    and ans.get("correct_option_id") in {o["id"] for o in opts} and bool((ans.get("explanation") or "").strip()))
        if q["kind"] == "written":
            m = q.get("marking") or {}
            return any(c.get("checks") for c in m.get("criteria", [])) and len(m.get("examples") or []) >= 3
        return bool(((q.get("grading") or {}).get("challenge") or {}).get("rubric"))

    def words(q: dict) -> set[str]:
        return set(re.findall(r"[a-z0-9]+", (q.get("statement_md") or "").lower()))

    near = 0
    by_topic = collections.defaultdict(list)
    for q in qs:
        if q["kind"] == "mcq":
            by_topic[q["topic_id"]].append(words(q))
    for ws in by_topic.values():
        for i in range(len(ws)):
            for j in range(i + 1, len(ws)):
                near += bool(ws[i] | ws[j]) and len(ws[i] & ws[j]) / len(ws[i] | ws[j]) >= 0.8
    module_topic = {m["module_id"]: m["topic_id"] for d in DOMAINS for m in rows(KB / f"domains/{d}/modules.csv")}
    statements = collections.Counter((q.get("statement_md") or "").strip() for q in qs)
    ids = collections.Counter(q["id"] for q in qs)
    all_topics = set().union(*topics.values())
    return {
        "resources": {"rows": len(res), "with_url": len(urls), "without_url": len(res) - len(urls), "distinct_urls": len(set(urls)),
                      "urls_in_sources_csv": sum(1 for u in urls if u in source_urls),
                      "without_url_in_sources_csv": sum(1 for r in res if not r["url"] and r["unit_id"] in by_id),
                      "module_resolves": sum(1 for r in res if r["module_id"] in module_topic),
                      "topic_disagrees_with_module": sum(1 for r in res if module_topic.get(r["module_id"], r["topic_id"]) != r["topic_id"])},
        "questions": {"items": len(qs), "kinds": dict(collections.Counter(q["kind"] for q in qs)), "interview_items": interview,
                      "duplicate_ids": sum(1 for v in ids.values() if v > 1),
                      "duplicate_statements": sum(v - 1 for k, v in statements.items() if k and v > 1),
                      "unknown_topic": sum(1 for q in qs if q["topic_id"] not in all_topics),
                      "well_formed": sum(1 for q in qs if well_formed(q)), "near_duplicate_mcq_pairs": near,
                      "origin": dict(origin), "local_copy_reuse_status": dict(local_status),
                      "local_copy_licences": dict(local_licence.most_common())},
        "topic_coverage": coverage,
        "goal_coverage": goals,
        "goal_must_totals": {k: sum(g[k] for g in goals) for k in ("must", "with_url_resource", "three_mcq")},
    }


def sources_csv(sources: list[dict]) -> dict:
    reuse = [s for s in sources if s["reuse_status"] == "Reuse under documented terms"]
    return {"rows": len(sources), "with_url": sum(1 for s in sources if s["source_url"]),
            "with_licence": sum(1 for s in sources if s["licence"]),
            "reuse_status": dict(collections.Counter(s["reuse_status"] for s in sources)),
            "reused_rows": len(reuse), "reused_licences": dict(collections.Counter(s["licence"] for s in reuse).most_common())}


def profiles(recorded: dict) -> dict:
    rules = json.loads((KB / "rules.json").read_text())
    confirmed = recorded["grade_scale"]
    points = rules["grades"]["points"]
    scale = set(points) | set(rules["grades"]["pass_fail"])
    courses = {c["course_id"]: c for c in rows(KB / "courses.csv")}
    extra = {c["course_id"]: c for c in json.loads((KB / "open_electives.json").read_text())["courses"]}
    extra |= {c["course_id"]: c for c in json.loads((KB / "minors.json").read_text())["courses"]}
    sc = rows(SEED / "student_courses.csv")
    students = rows(SEED / "students.csv")
    cg = collections.defaultdict(lambda: [0.0, 0.0])
    for r in sc:
        if r["grade"] in points:
            c = courses.get(r["course_id"]) or extra.get(r["course_id"])
            cr = float(c["credits"])
            cg[r["student_id"]][0] += cr * points[r["grade"]]
            cg[r["student_id"]][1] += cr
    cgpa = [a / b for a, b in cg.values() if b]
    return {"students": len(students), "course_records": len(sc),
            "records_resolve": sum(1 for r in sc if r["course_id"] in courses or r["course_id"] in extra),
            "graded_on_seed_scale": sum(1 for r in sc if r["grade"] == "" or r["grade"] in scale),
            "seed_grades": len(points), "scale_matches_confirmed": points == confirmed["points"],
            "levels_match_confirmed": rules["grades"].get("levels") == confirmed["levels"],
            "grade_scale_status": eligibility_label(rules["grades"]), "cgpa_students": len(cgpa),
            "cgpa_in_range": sum(1 for x in cgpa if 0 <= x <= 10),
            "with_goals_and_preferences": len(rows(SEED / "learner_settings.csv"))}


def eligibility_label(block: dict) -> str:
    """How the API labels a rule block: verified, assumed or placeholder (api/eligibility.provenance)."""
    sys.path.insert(0, str(ROOT / "apps/api/src"))
    from api.eligibility import provenance  # noqa: PLC0415

    p = provenance(block.get("status"), block.get("source"), meta=block)
    return f'{p["official_status"]}, can_assert={p["can_assert"]} ({p["validity"]["status"].lower()} validity)'


def pdf_authors() -> dict:
    """Author fields of the PDFs under data/, the one place an identifier turned up."""
    try:
        from pypdf import PdfReader  # noqa: PLC0415
    except ImportError:
        return {"skipped": "pypdf not installed"}
    out = {}
    for p in sorted(DATA.glob("*.pdf")):
        r = PdfReader(p)
        meta = r.metadata or {}
        xmp = r.trailer["/Root"].get("/Metadata")
        creator = bool(xmp) and "<dc:creator>" in xmp.get_object().get_data().decode("utf8", "replace")
        out[p.name] = {"author": str(meta.get("/Author") or ""), "xmp_creator": creator}
    return out


def statuses() -> dict:
    out = {}
    for name in ["calendar.json", "course_links.json", "minors.json", "open_electives.json", "opportunities.json", "rules.json",
                 "studio.json", "timetable.json", "guidance/goals.json"] + [f"domains/{d}/goals.json" for d in GOAL_DOMAINS]:
        s = str(json.loads((KB / name).read_text()).get("status") or "")
        out[name] = re.split(r"[,.:;]", s, maxsplit=1)[0].strip()
    return out


def main() -> None:
    recorded = json.loads((HERE / "recorded.json").read_text())
    sources = rows(DATA / "sources.csv")
    samples = []
    for s in recorded["review_samples"]:
        decidable = s["correct"] + s["wrong"]
        samples.append({**s, "decidable": decidable, "rate": round(100 * s["correct"] / decidable, 1) if decidable else None,
                        "ci95": wilson(s["correct"], decidable)})
    judge = {k: {"k": v[0], "n": v[1], "rate": round(100 * v[0] / v[1], 1), "ci95": wilson(*v)}
             for k, v in recorded["model_judge_prerequisites"].items() if isinstance(v, list)}
    figures = {
        "snapshot": snapshot(), "startup": startup(), "catalogue": catalogue(), "calendar": calendar(recorded),
        "skill_graph": skill_graph(), **resources_and_questions(sources), "sources_csv": sources_csv(sources),
        "profiles": profiles(recorded), "pdf_authors": pdf_authors(), "statuses": statuses(),
        "review_samples": samples, "model_judge": judge,
    }
    out = HERE / "output"
    out.mkdir(exist_ok=True)
    (out / "figures.json").write_text(json.dumps(figures, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(figures, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
