"""Stages 1-3: plan every skill, then draft, verify and repair every slot in batched rounds."""

import re
import time
import traceback

from . import prompts
from .backends import LLMRequest
from .config import LEVELS, MAX_ATTEMPTS, MAX_REPLACEMENTS, allowed_formats
from .schemas import McqPlan, SkillPlan, TaskPlan
from .state import State
from .verify import Defect, Need, parse, process_slot, review_slot

LLM_CHUNK = 512
DUPLICATE_JACCARD = 0.6
COPY_CONTAINMENT = 0.6
MIN_SHINGLES = 12


class Driver:
    """Advances many verification generators together, batching their model calls and sandbox jobs."""

    def __init__(self, llm, sandbox, state: State, log=print):
        self.llm, self.sandbox, self.state, self.log = llm, sandbox, state, log
        self.tokens = 0

    def ask(self, requests: list[LLMRequest]) -> list[dict]:
        keys = [r.key(self.llm.tag) for r in requests]
        replies = [self.state.cached(k) for k in keys]
        todo = [i for i, reply in enumerate(replies) if reply is None]
        if todo:
            tags = sorted({requests[i].tag for i in todo})
            self.log(f"  model: {len(todo)} calls ({', '.join(tags)}), {len(requests) - len(todo)} cached")
        size = getattr(self.llm, "batch_size", LLM_CHUNK)
        for start in range(0, len(todo), size):
            chunk = todo[start:start + size]
            began = time.monotonic()
            answers = self.llm([requests[i] for i in chunk])
            if len(answers) != len(chunk):
                raise RuntimeError("the model backend returned a different number of replies")
            # Never cache a transport failure as if it were the model's answer.
            self.state.save_calls([(keys[i], requests[i].tag, a) for i, a in zip(chunk, answers)
                                   if not str(a.get("finish_reason") or "").startswith("error")])
            for i, answer in zip(chunk, answers):
                replies[i] = answer
                self.tokens += answer.get("reasoning_tokens", 0) + answer.get("output_tokens", 0)
            if len(todo) > size:
                self.log(f"    {start + len(chunk)}/{len(todo)} in {time.monotonic() - began:.0f}s")
        return replies

    def run(self, generators: dict) -> dict:
        """Returns {key: ("ok", value) | ("defect", Defect) | ("error", message)}."""
        active, results = {}, {}

        def advance(key, generator, value):
            try:
                need = generator.send(value)
                if not isinstance(need, Need):
                    raise TypeError(f"unexpected yield {need!r}")
                active[key] = (generator, need)
            except StopIteration as stop:
                results[key] = ("ok", stop.value)
                active.pop(key, None)
            except Defect as defect:
                results[key] = ("defect", defect)
                active.pop(key, None)
            except Exception:  # a bug in a checker must not stop the whole build
                results[key] = ("error", traceback.format_exc(limit=3))
                active.pop(key, None)

        for key, generator in generators.items():
            advance(key, generator, None)
        while active:
            waiting = list(active.items())
            llm_needs = [(k, n) for k, (_, n) in waiting if n.kind == "llm"]
            run_needs = [(k, n) for k, (_, n) in waiting if n.kind == "run"]
            answers = {}
            if llm_needs:
                flat = self.ask([item for _, n in llm_needs for item in n.items])
                for key, need in llm_needs:
                    answers[key], flat = flat[:len(need.items)], flat[len(need.items):]
            if run_needs:
                jobs = [item for _, n in run_needs for item in n.items]
                self.log(f"  sandbox: {len(jobs)} runs")
                flat = self.sandbox(jobs)
                for key, need in run_needs:
                    answers[key], flat = flat[:len(need.items)], flat[len(need.items):]
            for key, (generator, _) in waiting:
                advance(key, generator, answers[key])
        return results


# ---------------------------------------------------------------- Stage 1: plan


def plan_skill(pack: dict, attempt: int):
    formats = allowed_formats(pack["track"], pack["domain"], pack["skill_id"])
    request = prompts.plan_request(pack, formats)
    request.nonce += f"-{attempt}"
    [reply] = yield Need("llm", [request])
    plan = parse(SkillPlan, reply).model_dump()
    known = {p["id"] for p in pack["passages"]}
    for level in LEVELS:
        for item in plan[level]["mcqs"] + plan[level]["tasks"]:
            item["passages"] = [p for p in item["passages"] if p in known]
            if item.get("format", "mcq") not in ("mcq", *formats):
                raise Defect(f"format {item['format']} is not allowed for this skill")
    return plan


def slots_from_plan(pack: dict, plan: dict) -> list[dict]:
    track, skill_id = pack["track"], pack["skill_id"]
    slug = skill_id.replace("_", "-")
    slots, seq = [], 0
    for level in LEVELS:
        entries = [("mcq", "mcq", m) for m in plan[level]["mcqs"]] + \
                  [("task", t["format"], t) for t in plan[level]["tasks"]]
        counters = {}
        for kind, fmt, entry in entries:
            seq += 1
            counters[fmt] = counters.get(fmt, 0) + 1
            siblings = [f"{e['objective']} — {e['scenario']}" for _, _, e in entries if e is not entry]
            spec = {key: value for key, value in entry.items() if key != "format"}
            spec.update(siblings=siblings, grounding=pack["grounding"])
            slots.append({
                "id": f"{fmt}-{track}-{slug}-{level.lower()}-{counters[fmt]:02d}",
                "track": track, "skill_id": skill_id, "level": level, "kind": kind, "format": fmt,
                "seq": seq, "spec": spec,
            })
    return slots


def run_plans(driver: Driver, state: State, packs: dict, log=print) -> None:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        todo = {key: pack for key, pack in packs.items()
                if (state.plan(*key) or {}).get("status") != "ok"
                and (state.plan(*key) or {}).get("attempts", 0) < MAX_ATTEMPTS}
        if not todo:
            break
        log(f"Planning {len(todo)} skills (attempt {attempt})")
        results = driver.run({key: plan_skill(pack, attempt) for key, pack in todo.items()})
        for key, (status, value) in results.items():
            if status == "ok":
                state.save_plan(*key, "ok", plan=value)
                state.add_slots(slots_from_plan(todo[key], value))
            else:
                state.save_plan(*key, "failed", error=str(value))
                log(f"  plan failed for {key[0]}/{key[1]}: {short_error(value)}")


def short_error(value) -> str:
    return str(value).strip().splitlines()[-1][:300] if str(value).strip() else "unknown error"


# ---------------------------------------------------------------- Stages 2-3: draft and verify


def shingles(text: str, size: int = 5) -> set:
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {" ".join(words[i:i + size]) for i in range(max(0, len(words) - size + 1))}


def item_text(slot: dict) -> str:
    draft = slot["draft"] or {}
    parts = [draft.get("statement", "")]
    if slot["format"] == "mcq":
        parts += [draft.get("correct", "")] + [d["text"] for d in draft.get("distractors", [])]
    return "\n".join(parts)


def review_duplicates(state: State, packs: dict, skills: list, log=print) -> None:
    """Send verified items that repeat an accepted sibling, or copy the lesson text, back for repair."""
    for key in skills:
        pack = packs[key]
        source = set().union(*(shingles(p["text"]) for p in pack["passages"])) if pack["passages"] else set()
        slots = state.slots(track=key[0], skills=[key[1]])
        accepted = [(s["id"], shingles(item_text(s))) for s in slots if s["status"] in ("approved", "needs_review")]
        for slot in (s for s in slots if s["status"] == "verified"):
            mine = shingles(item_text(slot))
            problem = None
            if len(mine) >= MIN_SHINGLES:
                if source and len(mine & source) / len(mine) > COPY_CONTAINMENT:
                    problem = "the item copies the lesson text; write an original scenario with fresh data"
                for other_id, other in accepted:
                    if other and len(mine & other) / len(mine | other) > DUPLICATE_JACCARD:
                        problem = f"the item is too similar to {other_id}; use a different scenario and data"
                        break
            if problem:
                retry(state, slot, problem)
            else:
                accepted.append((slot["id"], mine))


def retry(state: State, slot: dict, defect: str, draft=None) -> None:
    """Repair the slot next round, or redesign it once its drafts are used up."""
    fields = {"defects": [defect]}
    if draft is not None:
        fields["draft"] = draft
    if slot["attempts"] < MAX_ATTEMPTS:
        fields["status"] = "repairing"
    else:
        fields["status"] = "replan" if (slot.get("replacements") or 0) < MAX_REPLACEMENTS else "failed"
    state.update_slot(slot["id"], **fields)


def replan_slot(slot: dict, pack: dict, siblings: list[str]):
    request = prompts.replan_request(slot, pack, siblings, f"replan-{slot['id']}-{slot.get('replacements') or 0}")
    [reply] = yield Need("llm", [request])
    model = McqPlan if slot["kind"] == "mcq" else TaskPlan
    spec = parse(model, reply).model_dump()
    known = {p["id"] for p in pack["passages"]}
    spec["passages"] = [p for p in spec["passages"] if p in known]
    spec.pop("format", None)
    return spec


def run_replans(driver: Driver, state: State, packs: dict, keys: list, log=print, only=None) -> None:
    todo = [s for s in state.slots(statuses=["replan"]) if (s["track"], s["skill_id"]) in packs
            and (not only or s["id"] in only)]
    if not todo:
        return
    log(f"  redesigning {len(todo)} slots that failed {MAX_ATTEMPTS} drafts")
    generators = {}
    for slot in todo:
        others = state.slots(track=slot["track"], skills=[slot["skill_id"]])
        siblings = [f"{o['spec']['objective']} — {o['spec']['scenario']}" for o in others
                    if o["id"] != slot["id"] and o["level"] == slot["level"]]
        generators[slot["id"]] = replan_slot(slot, packs[(slot["track"], slot["skill_id"])], siblings)
    results = driver.run(generators)
    for slot in todo:
        status, value = results[slot["id"]]
        replacements = (slot.get("replacements") or 0) + 1
        if status != "ok":
            failed = replacements > MAX_REPLACEMENTS
            state.update_slot(slot["id"], status="failed" if failed else "replan", replacements=replacements,
                              defects=[f"redesign failed: {short_error(value)}"])
            continue
        spec = {**value, "siblings": slot["spec"].get("siblings", []), "grounding": slot["spec"].get("grounding")}
        state.update_slot(slot["id"], status="pending", spec=spec, attempts=0, defects=[], draft=None, result=None,
                          flags=[], replacements=replacements)


def run_reviews(driver: Driver, state: State, packs: dict, keys: list, human_review: bool, log=print) -> None:
    todo = [s for track in {k[0] for k in keys}
            for s in state.slots(statuses=["verified"], track=track, skills=[k[1] for k in keys if k[0] == track])]
    if not todo:
        return
    log(f"  reviewing {len(todo)} verified items")
    results = driver.run({s["id"]: review_slot(s, packs[(s["track"], s["skill_id"])]) for s in todo})
    for slot in todo:
        status, value = results[slot["id"]]
        if status == "ok":
            result = {**(slot["result"] or {}), "review": value}
            hold = human_review and bool(slot["flags"])
            state.update_slot(slot["id"], status="needs_review" if hold else "approved", result=result)
        else:
            message = str(value) if status == "defect" else f"internal error: {short_error(value)}"
            retry(state, slot, message)


def run_slots(driver: Driver, state: State, packs: dict, log=print, only: set | None = None,
              human_review: bool = False) -> None:
    """Draft, verify, deduplicate and review until every selected slot is approved or out of budget."""
    keys = list(packs)
    tracks = {k[0] for k in keys}
    active = ("pending", "repairing", "replan", "verified")
    for round_number in range(1, MAX_ATTEMPTS * (MAX_REPLACEMENTS + 1) + 2):
        run_replans(driver, state, packs, keys, log, only)
        todo = [s for track in tracks
                for s in state.slots(statuses=["pending", "repairing"], track=track,
                                     skills=[k[1] for k in keys if k[0] == track])
                if not only or s["id"] in only]
        if todo:
            log(f"Round {round_number}: drafting and verifying {len(todo)} slots")
            results = driver.run({s["id"]: process_slot(s, packs[(s["track"], s["skill_id"])]) for s in todo})
            for slot in todo:
                status, value = results[slot["id"]]
                slot["attempts"] += 1
                if status == "ok":
                    draft, result, flags = value
                    result = {**result, "model": getattr(driver.llm, "model_name", driver.llm.tag)}
                    if slot["spec"].get("grounding") == "description_only":
                        flags = [*flags, "description_only"]
                    state.update_slot(slot["id"], status="verified", attempts=slot["attempts"], draft=draft,
                                      result=result, flags=sorted(set(flags)), defects=[])
                else:
                    message = str(value) if status == "defect" else f"internal error: {short_error(value)}"
                    draft = value.draft if status == "defect" and value.draft else slot["draft"]
                    state.update_slot(slot["id"], attempts=slot["attempts"])
                    retry(state, slot, message, draft)
        review_duplicates(state, packs, keys, log)
        run_reviews(driver, state, packs, keys, human_review, log)
        log(f"  status now {state.counts()}")
        remaining = [s for track in tracks
                     for s in state.slots(statuses=active, track=track, skills=[k[1] for k in keys if k[0] == track])
                     if not only or s["id"] in only]
        if not remaining:
            break
