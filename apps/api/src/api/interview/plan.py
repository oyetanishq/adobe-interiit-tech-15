"""The interview's plan: every turn, chosen by code before the first question (docs/assessment/ai-interviewer.md, section 3).

Random choices use a generator seeded with the session's seed, so the same inputs and the same seed give the same
interview. A retake gets a new seed: different items of the same kinds. Items the student met before come last.

A turn is one of:
- item       an interview item (seed): pitch, motivation, behavioural, situational, format, or a template with its
             slots filled from the checked reading of a resume or JD
- mcq        a bank multiple-choice question (rapid-fire), marked against its key
- written    a bank written question, marked twice against its guide (it counts toward mastery)
- practical  a bank coding, SQL or notebook task, marked by the grader's hidden tests; usually followed by
             "explain your solution" (the item tpl-explain-solution, its marker given the task's reference solution)

The DSA round (`dsa`) is the one plan the student chooses: its topics, level, number of problems and time. Their
estimates play no part in it.

Every turn carries `why`: the reason it was chosen, shown in the report.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from api import bank
from api.engine import kb
from api.interview import items
from api.interview.parse import FINANCE_SKILLS, skill_ids

EDITOR = bank.EDITOR  # tasks answered in the page's editor: code, SQL, notebooks
TIME = {"mcq": 60, "written": 360, "practical": 1800}
RAPID_FIRE = 4
EXPLAIN = "tpl-explain-solution"


@dataclass
class Context:
    track: str
    seed: str
    met: set[str] = field(default_factory=set)  # bank questions already answered
    asked: set[str] = field(default_factory=set)  # interview items asked in earlier interviews
    practised: dict[str, int] = field(default_factory=dict)  # competency -> times asked before
    estimates: dict[str, float] = field(default_factory=dict)  # topic -> the student's estimate
    grader: bool = True  # is the practical grader configured?

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)


def _turn(kind: str, ref: str, why: str, *, round_: str, time_s: int, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "ref": ref, "why": why, "round": round_, "time_s": time_s, **{k: v for k, v in extra.items() if v is not None}}


def _choose(ctx: Context, pool: list[items.Item]) -> items.Item | None:
    """One item: a new one when there is one, picked with the session's generator."""
    if not pool:
        return None
    fresh = [i for i in pool if i.id not in ctx.asked]
    return ctx.rng.choice(sorted(fresh or pool, key=lambda i: i.id))


def item_turn(it: items.Item, why: str, slots: dict[str, str] | None = None, **extra: Any) -> dict[str, Any]:
    return _turn("item", it.id, why, round_=it.round, time_s=it.time_s, slots=slots or None, **extra)


def competencies(ctx: Context, n: int, prefer: list[str] | None = None) -> list[str]:
    """Which competencies to ask: those the JD names first, then the ones practised least."""
    rest = list(items.COMPETENCIES)
    ctx.rng.shuffle(rest)
    rest.sort(key=lambda c: ctx.practised.get(c, 0))
    out = [c for c in (prefer or []) if c in items.COMPETENCIES]
    return list(dict.fromkeys(out + rest))[:n]


def behavioural(ctx: Context, track: str, n: int, prefer: list[str] | None = None, why: str = "") -> list[dict[str, Any]]:
    out = []
    pool = items.for_track(track, "behavioural")
    for comp in competencies(ctx, len(items.COMPETENCIES), prefer):
        it = _choose(ctx, [i for i in pool if i.competency == comp])
        if it is not None:
            reason = why or (f"The role asks for this: {comp}" if prefer and comp in prefer else f"{items.COMPETENCIES[comp]}: one of the competencies you've practised least")
            out.append(item_turn(it, reason, competency=comp))
        if len(out) == n:
            break
    return out


def one(ctx: Context, track: str, rnd: str, why: str) -> list[dict[str, Any]]:
    it = _choose(ctx, items.for_track(track, rnd))
    return [item_turn(it, why)] if it else []


# ---------------------------------------------------------------- bank questions


def level_for(p: float | None) -> int:
    """The level to ask from the student's estimate on the topic: unknown is a typical placement level."""
    if p is None:
        return 2
    return 1 if p < 0.4 else 2 if p < 0.8 else 3


def bank_pick(ctx: Context, skill_id: str, kinds: set[str], level: int | None = None, software: set[str] | None = None, avoid: set[str] | None = None) -> bank.Question | None:
    """One bank question of the skill: not met before when possible, nearest the level, picked with the seed."""
    avoid = avoid or set()
    pool = []
    for t in kb().topics.values():
        if t.skill_id != skill_id:
            continue
        target = level or level_for(ctx.estimates.get(t.topic_id))
        for q in bank.topic_questions(t.topic_id):
            if q.kind in kinds and (software is None or q.software in software) and q.id not in avoid:
                pool.append((q.id in ctx.met, abs((q.level or 2) - target), q.id, q))
    if not pool:
        return None
    pool.sort(key=lambda x: x[:3])
    best = [x for x in pool if x[:2] == pool[0][:2]]
    return ctx.rng.choice(best)[3]


def bank_turn(q: bank.Question, why: str, round_: str = "technical", **extra: Any) -> dict[str, Any]:
    return _turn(q.kind, q.id, why, round_=round_, time_s=TIME[q.kind], skill_id=q.skill_id, **extra)


def practical_turns(ctx: Context, skill_ids_: list[str], why: str, level: int | None = None, explain: bool = True, avoid: set[str] | None = None) -> list[dict[str, Any]]:
    """A hands-on task on the skill with the most tasks, and "explain your solution" after it."""
    if not ctx.grader:
        return []
    ranked = sorted(dict.fromkeys(skill_ids_), key=lambda s: -sum(1 for t in kb().topics.values() if t.skill_id == s for q in bank.topic_questions(t.topic_id) if q.software in EDITOR))
    for sid in ranked:
        q = bank_pick(ctx, sid, {"practical"}, level, EDITOR, avoid)
        if q is None:
            continue
        out = [bank_turn(q, why)]
        tpl = items.get(EXPLAIN)
        if explain and tpl is not None:
            out.append(item_turn(tpl, "Interviewers ask you to explain your code: the idea, its cost, an edge case", {"task": q.title}, explains=q.id))
        return out
    return []


def technical(ctx: Context, skill_id: str, why: str, level: int | None = None, lead_in: str | None = None, avoid: set[str] | None = None, **extra: Any) -> list[dict[str, Any]]:
    """One question that tests a skill: a written one when the bank has it (it shows understanding), else an MCQ."""
    q = bank_pick(ctx, skill_id, {"written"}, level, avoid=avoid) or bank_pick(ctx, skill_id, {"mcq"}, level, avoid=avoid)
    return [bank_turn(q, why, lead_in=lead_in, **extra)] if q else []


def rapid_fire(ctx: Context, skills: list[str], n: int, why: str, avoid: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for k in range(n * 3):
        if len(out) == n or not skills:
            break
        q = bank_pick(ctx, skills[k % len(skills)], {"mcq"}, avoid=avoid | {t["ref"] for t in out})
        if q:
            out.append(bank_turn(q, why, round_="rapid"))
    return out


def _used(turns: list[dict[str, Any]]) -> set[str]:
    return {t["ref"] for t in turns}


# ---------------------------------------------------------------- the modes read or chosen for the student


def hr(ctx: Context) -> list[dict[str, Any]]:
    t = ctx.track
    turns = one(ctx, t, "pitch", "Every interview opens with it")
    turns += one(ctx, t, "motivation", "Why this field: asked in almost every HR round")
    turns += behavioural(ctx, t, 3)
    turns += one(ctx, t, "situational", f"A {items.TRACKS[t]} situation: what you would do, in order")
    return turns


def _projects(parse: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(parse["projects"], key=lambda p: (-(len(p["techs"]) + len(p["claims"])), p["key"]))


def resume(ctx: Context, parse: dict[str, Any]) -> list[dict[str, Any]]:
    t = ctx.track
    turns = one(ctx, t, "pitch", "Every interview opens with it")
    projects = _projects(parse)
    if projects:
        p = projects[0]
        it = items.get("tpl-resume-project-deep-dive")
        if it:
            turns.append(item_turn(it, f"Your most detailed project: {p['name']}", {"project": p["name"]}, project=p["key"]))
        tech = next((x for x in p["techs"] if x["skill_id"]), p["techs"][0] if p["techs"] else None)
        it = items.get("tpl-resume-tech-choice")
        if tech and it:
            turns.append(item_turn(it, f"You used {tech['name']} in {p['name']}: can you defend the choice?", {"project": p["name"], "tech": tech["name"]}, project=p["key"]))
    if len(projects) > 1:
        p = projects[1]
        domains = {x["skill_id"].split("_")[0] for x in p["techs"] + p["claims"] if x.get("skill_id")}
        names = ["tpl-resume-hardest-bug", "tpl-resume-metric", "tpl-resume-redo", "tpl-resume-scale", "tpl-resume-team"] + (["tpl-resume-data"] if "aiml" in domains else [])
        pool = [i for i in map(items.get, names) if i]
        it = _choose(ctx, pool)
        if it:
            turns.append(item_turn(it, f"A second project: {p['name']}", {"project": p["name"]}, project=p["key"]))
    if parse["experience"]:
        e = parse["experience"][0]
        it = items.get("tpl-resume-internship")
        if it:
            turns.append(item_turn(it, f"Your time as {e['role']} at {e['org']}", {"org": e["org"], "role": e["role"]}, experience=e["key"]))

    # claim checks: two skills the resume claims, each tested with a bank question. A skill behind a sentence the
    # student wrote ("Reduced response time by 60% with Redis caching") comes before one only listed; then the
    # skills mentioned most
    counts: dict[str, int] = {}
    for sid in skill_ids(parse):
        counts[sid] = counts.get(sid, 0) + 1
    claims = [c for p in parse["projects"] for c in p["claims"]] + [c for e in parse["experience"] for c in e["claims"]]
    claimed = {c["skill_id"] for c in claims if c["skill_id"]}
    for sid in sorted(counts, key=lambda s: (s not in claimed, -counts[s], s))[:2]:
        claim = next((c for c in claims if c["skill_id"] == sid), None)
        name = kb().skills[sid]
        lead = f"Your resume says: “{claim['quote']}”. Let’s check the skill behind it." if claim else f"Your resume lists {name}. Let’s check it."
        why = f"Checks a claim on your resume ({name}) with a question that has a fixed answer"
        got = technical(ctx, sid, why, lead_in=lead, avoid=_used(turns), claim=claim["key"] if claim else None, claim_skill=sid)
        if not got and claim and (it := items.get("tpl-resume-claim")):
            got = [item_turn(it, why, {"claim": claim["quote"]}, claim=claim["key"], claim_skill=sid)]
        turns += got
    turns += behavioural(ctx, t, 1)
    return turns


def jd(ctx: Context, parse: dict[str, Any]) -> list[dict[str, Any]]:
    t = ctx.track
    turns = one(ctx, t, "pitch", "Every interview opens with it")
    title = (parse.get("title") or {}).get("quote")
    it = items.get("tpl-jd-why-role")
    turns += [item_turn(it, "Why this role, and what you'd bring", {"role": title})] if title and it else one(ctx, t, "motivation", "Why this field")
    turns += behavioural(ctx, t, 2, prefer=[c["competency"] for c in parse["competencies"]])
    must = [m["skill_id"] for m in parse["must"]]
    for m in parse["must"][:2]:
        turns += technical(ctx, m["skill_id"], f"A must-have skill: {kb().skills[m['skill_id']]}", lead_in=f"The role asks for “{m['quote']}”.", avoid=_used(turns), jd_skill=m["skill_id"])
    turns += rapid_fire(ctx, must, RAPID_FIRE, "Rapid-fire on the must-have skills", _used(turns))
    turns += practical_turns(ctx, must, "A hands-on task on a must-have skill", avoid=_used(turns))
    for m in parse["must"]:
        tested = any(ctx.estimates.get(tp.topic_id) is not None for tp in kb().topics.values() if tp.skill_id == m["skill_id"])
        it = items.get("tpl-jd-gap")
        if not tested and it:
            turns.append(item_turn(it, f"The role needs {kb().skills[m['skill_id']]} and you have no evidence on it yet", {"skill": m["quote"]}, jd_skill=m["skill_id"]))
            break
    return turns


def opportunity_track(opp: dict[str, Any]) -> str:
    domain = opp.get("domain", "sde")
    if domain == "cbf":
        fmt = items.opportunity_format(opp.get("type", ""))
        return "finance" if fmt == "stock_pitch" or set(opp.get("required") or {}) & FINANCE_SKILLS else "business"
    return domain if domain in items.TRACKS else "sde"


def opportunity(ctx: Context, opp: dict[str, Any]) -> list[dict[str, Any]]:
    fmt = items.opportunity_format(opp.get("type", ""))
    required = sorted((opp.get("required") or {}).items(), key=lambda kv: (-kv[1], kv[0]))
    required = [(s, lvl) for s, lvl in required if s in kb().skills]
    skills = [s for s, _ in required] or [s for s in opp.get("exercises", []) if s in kb().skills]
    name = opp.get("name", "the opportunity")
    if fmt == "timed_screen":
        turns: list[dict[str, Any]] = []
        for _ in range(2):
            turns += practical_turns(ctx, skills, f"{name} selects with timed coding problems", level=required[0][1] if required else None, explain=False, avoid=_used(turns))
        if turns:
            return turns
        fmt = "standard"  # no grader, or no task on its skills: a standard interview on the same skills instead
    turns = one(ctx, ctx.track, "pitch", "Every interview opens with it")
    if fmt != "standard":
        pool = [i for i in items.every() if i.round == "format" and fmt in i.formats]
        for _ in range(2):
            it = _choose(ctx, [i for i in pool if i.id not in _used(turns)])
            if it:
                turns.append(item_turn(it, f"{items.FORMATS[fmt]}: how {opp.get('type', 'this')} selections run"))
    turns += behavioural(ctx, ctx.track, 2 if fmt == "standard" else 1)
    for sid, lvl in required[:2]:
        turns += technical(ctx, sid, f"{name} asks for {kb().skills[sid]} at level {lvl}", level=lvl, lead_in=f"{name} needs {kb().skills[sid]} at level {lvl} of 3.", avoid=_used(turns), opp_skill=sid)
    if fmt in ("proposal_pitch", "idea_pitch", "standard"):
        turns += practical_turns(ctx, skills, f"A hands-on task on a skill {name} needs", level=required[0][1] if required else None, avoid=_used(turns))
    return turns


# ---------------------------------------------------------------- the DSA round: problems the student chooses

DSA_SKILLS = ("sde_data_structures_and_algorithms", "dsa")  # the bank's DSA skill; "dsa" in the test bank
DSA_LEVELS = {"easy": 1, "medium": 2, "hard": 3}
DSA_LEVEL_NAMES = {v: k for k, v in DSA_LEVELS.items()}
DSA_RISING = "rising"  # each problem harder than the one before
DSA_RISE = {1: [2], 2: [2, 3], 3: [1, 2, 3]}
DSA_COUNTS = (1, 2, 3)
DSA_MINUTES = (10, 60)  # the time for each problem, at least and at most
DSA_DEFAULTS: dict[str, Any] = {"topics": [], "level": DSA_RISING, "count": 2, "minutes": 25, "explain": True}


def _level(q: bank.Question) -> int:
    return q.level or 2  # a problem without a level is taken as medium


def dsa_pool(skill_id: str) -> list[bank.Question]:
    """The coding problems of a skill, answered in the editor (C++ or Python)."""
    return [q for t in kb().topics.values() if t.skill_id == skill_id for q in bank.topic_questions(t.topic_id) if q.kind == "practical" and q.software == "code"]


def dsa_skill() -> str | None:
    """The skill whose coding problems make the round: of DSA_SKILLS, the one with the most."""
    counts = {s: len(dsa_pool(s)) for s in DSA_SKILLS if s in kb().skills}
    best = max(counts, key=lambda s: counts[s], default=None)
    return best if best and counts[best] else None


def dsa_catalogue() -> dict[str, Any] | None:
    """What the student can choose from: each topic with its problems at each level."""
    sid = dsa_skill()
    if sid is None:
        return None
    topics: dict[str, dict[str, Any]] = {}
    for q in dsa_pool(sid):
        t = topics.setdefault(q.topic_id, {"id": q.topic_id, "name": kb().topics[q.topic_id].name, "levels": dict.fromkeys(DSA_LEVELS, 0)})
        t["levels"][DSA_LEVEL_NAMES[_level(q)]] += 1
    return {
        "skill": sid,
        "topics": sorted(topics.values(), key=lambda t: (-sum(t["levels"].values()), t["name"])),
        "levels": [DSA_RISING, *DSA_LEVELS],
        "counts": list(DSA_COUNTS),
        "minutes": list(DSA_MINUTES),
        "defaults": DSA_DEFAULTS,
    }


def dsa_options(raw: dict[str, Any]) -> dict[str, Any]:
    """The student's choices, checked (ValueError for one that can't be used); what isn't given is the default."""
    sid = dsa_skill()
    if sid is None:
        raise ValueError("There are no coding problems in the bank yet")
    known = {q.topic_id for q in dsa_pool(sid)}
    topics = list(dict.fromkeys(t for t in raw.get("topics") or [] if t))
    if bad := [t for t in topics if t not in known]:
        raise ValueError(f"Unknown topic: {bad[0]}")
    level = raw.get("level") or DSA_DEFAULTS["level"]
    if level != DSA_RISING and level not in DSA_LEVELS:
        raise ValueError("Choose easy, medium, hard or getting harder")
    count = int(raw.get("count") or DSA_DEFAULTS["count"])
    if count not in DSA_COUNTS:
        raise ValueError(f"Choose {', '.join(map(str, DSA_COUNTS[:-1]))} or {DSA_COUNTS[-1]} problems")
    minutes = int(raw.get("minutes") or DSA_DEFAULTS["minutes"])
    if not DSA_MINUTES[0] <= minutes <= DSA_MINUTES[1]:
        raise ValueError(f"Give each problem {DSA_MINUTES[0]} to {DSA_MINUTES[1]} minutes")
    explain = DSA_DEFAULTS["explain"] if raw.get("explain") is None else bool(raw["explain"])
    return {"kind": "dsa", "skill": sid, "topics": topics, "level": level, "count": count, "minutes": minutes, "explain": explain}


def dsa(ctx: Context, opts: dict[str, Any]) -> list[dict[str, Any]]:
    """The DSA round: `count` coding problems from the topics chosen (any topic when none was), at the level chosen or
    getting harder, each timed, and "explain your solution" after each if chosen. Nearest the level comes first; then
    a topic not used yet (two topics chosen: one problem from each); then a problem not met before."""
    pool = [q for q in dsa_pool(opts["skill"]) if not opts["topics"] or q.topic_id in opts["topics"]]
    wanted = DSA_RISE[opts["count"]] if opts["level"] == DSA_RISING else [DSA_LEVELS[opts["level"]]] * opts["count"]
    tpl = items.get(EXPLAIN) if opts["explain"] else None
    turns: list[dict[str, Any]] = []
    used: set[str] = set()
    topics_used: set[str] = set()
    for n, want in enumerate(wanted, 1):
        options = [q for q in pool if q.id not in used]
        if not options:
            break

        def rank(q: bank.Question, want: int = want) -> tuple[int, bool, bool]:
            return abs(_level(q) - want), q.topic_id in topics_used, q.id in ctx.met

        top = min(map(rank, options))
        q = ctx.rng.choice(sorted((q for q in options if rank(q) == top), key=lambda q: q.id))
        used.add(q.id)
        topics_used.add(q.topic_id)
        nearest = f" (no {DSA_LEVEL_NAMES[want]} problem left on your topics, so the nearest level)" if q.level is not None and q.level != want else ""
        level = DSA_LEVEL_NAMES[q.level] if q.level else None
        why = f"Problem {n} of {opts['count']}: {kb().topics[q.topic_id].name}" + (f", {level}" if level else "") + nearest
        turns.append(_turn("practical", q.id, why, round_="dsa", time_s=opts["minutes"] * 60, skill_id=q.skill_id, timed=True, problem=n, level=level))
        if tpl is not None:
            turns.append(item_turn(tpl, "Interviewers ask you to explain your code: the idea, its cost, an edge case", {"task": q.title}, explains=q.id))
    return turns


def build(mode: str, ctx: Context, parse: dict[str, Any] | None = None, opp: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if mode == "hr":
        turns = hr(ctx)
    elif mode == "resume":
        turns = resume(ctx, parse or {"projects": [], "experience": [], "skills": [], "kind": "resume"})
    elif mode == "jd":
        turns = jd(ctx, parse or {"must": [], "nice": [], "competencies": [], "kind": "jd"})
    elif mode == "opportunity":
        turns = opportunity(ctx, opp or {})
    elif mode == "dsa":
        turns = dsa(ctx, parse or dsa_options({})) if ctx.grader else []
    else:
        raise ValueError(f"unknown mode {mode}")
    return [{**t, "position": n} for n, t in enumerate(turns)]
