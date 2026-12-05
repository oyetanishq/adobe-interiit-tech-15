"""Question bank. Same rule as the rest of the pipeline: THE LLM WRITES, CODE VALIDATES, A HUMAN AUDITS.

For every skill: pick well-spread text chunks of the units mapped to it -> plan a mix of question types / levels / difficulties ->
the LLM writes ONE question per (chunk, slot) and must copy a verbatim supporting sentence -> code rejects anything that fails the
checks below -> a second model answers the survivors from the chunk (answerability) -> blinded human audit with decoys.

Question types (grading): mcq, multi_select, fill_blank, short_answer, code_trace  = auto-graded;   explain = rubric (key points).
Nothing is written to domains/<name>/questions.csv unless a human accepts it (or --accept-ready is given on purpose).
"""
import json, math, random, re, subprocess, sys, tempfile, unicodedata
from pathlib import Path
import pandas as pd
import gb
from gb_llm import LLM, parse_json
from gb_propose import Tfidf
from gb_validate import wilson

SYS = "You are a careful assessment writer. Reply with JSON only, no commentary."
AUTO = {"mcq", "multi_select", "fill_blank", "short_answer", "code_trace"}
LEVELS = {"recall", "understand", "apply", "analyse"}
DIFFS = {"easy", "medium", "hard"}
# deterministic mix, cycled per skill; the diversity is set by this plan, not hoped for from the model
PATTERN = [("mcq", "recall"), ("fill_blank", "recall"), ("short_answer", "understand"), ("mcq", "apply"), ("explain", "understand"),
           ("code_trace", "apply"), ("multi_select", "analyse"), ("mcq", "analyse"), ("short_answer", "recall"), ("explain", "analyse"),
           ("fill_blank", "understand"), ("mcq", "understand")]
DEFAULTS = dict(max_per_skill=12, min_per_skill=3, words_per_question=600, chunk_min_words=60, chunk_max_chars=1400, per_prompt=25,
                dup_threshold=0.8, run_code=True, mmr_lambda=0.6, types=["mcq", "explain"])
CODE_RX = re.compile(r"```|^ {4}\S|\bdef \w+\(|#include|public static|int main|\bprint\(|console\.log|\bfor \w+ in\b", re.M)
UNSAFE_RX = re.compile(r"\b(import\s+(os|sys|subprocess|socket|shutil|pathlib|requests|urllib|ctypes|multiprocessing|threading)|from\s+(os|sys|subprocess|socket|shutil)\b|open\(|__import__|exec\(|eval\(|input\(|compile\()")
REF_RX = re.compile(r"\b(the (passage|text|excerpt|article|reading|lecture|chapter|author)|according to the|as (described|mentioned|stated) (above|in)|in the (above|following) (text|passage))\b", re.I)


def norm(s):
    s = str(s or "").lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", s)).strip()


_CTRL = {"\x0c": "f", "\x08": "b", "\t": "t", "\n": "n", "\r": "r", "\x0b": "v"}


def _alnum(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).lower())


def quote_in(quote, text):
    """verbatim test that ignores punctuation, spacing, markdown and unicode look-alikes (non-breaking hyphen, curly quotes).
    A JSON escape the model produced by accident (\\frac -> form feed + 'rac') is also undone. Still requires every letter and digit, in order."""
    q0 = str(quote or ""); t = _alnum(str(text or ""))
    a = _alnum(re.sub(r"[\x00-\x08\x0b\x0c]", "", q0))
    b = _alnum("".join(_CTRL.get(ch, ch) if ch in "\x0c\x08\x0b" else ch for ch in q0))
    return len(a) >= 8 and (a in t or b in t)


BOILER = re.compile(r"(your browser does not support|watch it offline|download (the )?video|select language|table of contents|isbn|all rights reserved|creative commons|"
                    r"instructor/speaker|recorded in (fall|spring)|licen[cs]e|cookie|subscribe|privacy policy|^readings?$|^- (download|english)|click here|sign in|log in)", re.I)


def clean(text):
    """drop boilerplate paragraphs (player notices, citations, nav) so no question is written about them; the cleaned text is what the model sees AND what quotes are checked against."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", str(text or "")) if p.strip()]
    return "\n\n".join(p for p in paras if not (BOILER.search(p) and len(p.split()) < 60))


def has_code(t):
    return bool(CODE_RX.search(t or ""))


def cfgq(cfg):
    return {**DEFAULTS, **cfg.get("questions", {})}


# ------------------------------------------------------------------ 1. which text, how many questions
def usable(text, q):
    t = str(text or ""); w = len(t.split())
    return w >= q["chunk_min_words"] and sum(c.isalpha() for c in t) / max(1, len(t)) >= 0.5


def plan_n(words, n_chunks, q):
    if n_chunks == 0: return 0
    n = min(q["max_per_skill"], max(q["min_per_skill"], int(words // q["words_per_question"])))
    return min(n, 2 * n_chunks)                 # never more than two questions per distinct chunk


def mmr(cands, rel, tf, vecs, k, lam):
    """maximal marginal relevance: relevant to the skill AND different from what is already chosen (the embedding step is TF-IDF cosine)."""
    chosen, rest = [], list(cands)
    while rest and len(chosen) < k:
        best = max(rest, key=lambda c: lam * rel[c] - (1 - lam) * max([tf.cos(vecs[c], vecs[x]) for x in chosen] or [0]))
        chosen.append(best); rest.remove(best)
    return chosen


def build_slots(cfg, SK, units, ch, only=None):
    q = cfgq(cfg)
    rsm, _ = gb.map_units(units, SK, cfg["_dir"], cfg)
    files = gb.file_table(ch); L, _ = gb.link_content(units, files)
    file_unit = L.sort_values("scope", ascending=False).drop_duplicates("file").set_index("file").unit_id.to_dict()
    text = {k: clean(v) for k, v in zip(ch.chunk_id.astype(str), ch.text.fillna("").astype(str))}
    ref = {str(c): (str(t or ""), str(u or "")) for c, t, u in zip(ch.chunk_id, ch.page_title, ch.page_url)}
    pattern = [x for x in PATTERN if x[0] in q["types"]] or PATTERN
    by_file = {}
    for cid in text: by_file.setdefault(cid.split("#")[0], []).append(cid)
    tf = Tfidf(list(text.values()) or [""])
    slots, info = [], []
    for sid, s in SK.items():
        if only and sid not in only: continue
        if s["generic"]: continue
        us = rsm[rsm.skill_id == sid].unit_id.unique()
        fl = L[L.unit_id.isin(us)].file.unique()
        cands = [c for f in fl for c in by_file.get(f, []) if usable(text[c], q)]
        cands = list(dict.fromkeys(cands))
        if s["rx"] is not None:                 # keep chunks that actually use the skill's own vocabulary; fall back only if too few
            on = [c for c in cands if s["rx"].search(text[c])]
            if len(on) >= min(q["min_per_skill"], len(cands)): cands = on
        words = sum(len(text[c].split()) for c in cands)
        n = plan_n(words, len(cands), q)
        info.append(dict(skill_id=sid, label=s["label"], units=len(us), chunks=len(cands), words=words, target=n))
        if not n: continue
        sv = tf.vec(f"{s['label']} {s['desc']}"); vecs = {c: tf.vec(text[c]) for c in cands}
        rel = {c: tf.cos(sv, vecs[c]) for c in cands}
        order = mmr(cands, rel, tf, vecs, min(len(cands), n), q["mmr_lambda"])
        order = (order * 2)[:n] if len(order) < n else order
        code_chunks = [c for c in order if has_code(text[c])]
        for k in range(n):
            typ, lvl = pattern[k % len(pattern)]; c = order[k]
            if typ == "code_trace":
                if code_chunks: c = code_chunks[k % len(code_chunks)]
                else: typ, lvl = "mcq", "apply"
            diff = {"recall": "easy", "understand": "easy" if k % 2 == 0 else "medium", "apply": "medium", "analyse": "hard"}[lvl]
            slots.append(dict(slot=f"{sid}-q{k + 1:02d}", skill_id=sid, type=typ, level=lvl, difficulty=diff, chunk_id=c,
                              unit_id=file_unit.get(c.split("#")[0], ""), text=text[c], ref_title=ref.get(c, ("", ""))[0], ref_url=ref.get(c, ("", ""))[1]))
    return slots, pd.DataFrame(info), text


# ------------------------------------------------------------------ 2. prompt
FORMAT = """Return a JSON list with one object per SLOT, in the same order. Each object:
{"slot": id, "type": same as the slot, "question": str, "options": [...] (mcq: EXACTLY 4, no "A)" prefixes; multi_select: 5), "answer": see below,
 "code": str (code_trace only), "language": "python" (code_trace only), "criteria": [...] and "examples": [...] (explain only, see below),
 "rationale": str, "support_quote": ONE sentence copied EXACTLY (character for character) from that slot's EXCERPT}
rationale = the explanation a student reads AFTER answering: one or two sentences saying WHY the answer is right. It must make sense on its own:
never write 'the excerpt', 'the text' or 'the source' in it.
answer: mcq -> one letter "A".."D";  multi_select -> list of letters (2-3 correct);  fill_blank -> list of accepted answers for the single blank;
short_answer -> list of accepted answers (1-3 words each);  code_trace -> the exact printed output;  explain -> omit.
explain = a WRITTEN task (a short scenario or prompt the student answers in 3-6 sentences), marked with a rubric. Give
 "criteria": 2 or 3 items (NEVER 1; the task must ask for two or three separate things, so each criterion is one thing) {"id": short_snake_case, "rubric": one line the answer must satisfy, "checks": EXACTLY 2 items per criterion (not 1, not 3)
     {"id": short_snake_case, "earns": the concrete content that earns this point, "not_enough": the common near-miss answer that must NOT earn it}}
 "examples": exactly 3 answers to THIS task, in this order: {"label": "strong", "answer": str, "found": [check ids written "<criterion id>.<check id>"]},
     {"label": "middle", ...} (earns at least one check but NOT all: leave at least one check out of its "found"), {"label": "weak", ..., "found": []} (earns none). The strong answer earns EVERY check.
If the excerpt cannot support the slot, return {"slot": id, "skip": "reason"} instead of forcing a weak question."""
RULES = """Rules: the question must be answerable by someone who has LEARNED the skill, without seeing the excerpt: never write 'the passage / the text / according to the author'.
It must test the SKILL named in the slot, not trivia of the source. If the excerpt is mainly about a DIFFERENT topic or tool than the named skill (for example a NumPy helper, a different algorithm), return a skip instead. Only claim what the excerpt supports; do not generalise a limit of one implementation into a rule of the method. Do not include the answer in the question. fill_blank: write exactly one '_____'.
mcq/multi_select: distractors must be plausible misconceptions, similar length, no 'all of the above' / 'none of the above', options not repeating each other.
code_trace: a small deterministic Python program (<= 12 lines, no input, no files; standard library, or numpy/scikit-learn only if the excerpt uses it) that prints its result; 'answer' is exactly what it prints. Never print raw floating-point numbers: print integers, or wrap in round(x, 2).
explain: a question answerable in one or two sentences; key_points are the facts a correct answer must contain.
Level meaning: recall = state a fact/term; understand = explain/interpret; apply = use it on a new small case; analyse = compare, find the error, or decide which approach fits and why."""


def make_prompt(batch, SK, qcfg):
    parts = []
    for s in batch:
        sk = SK[s["skill_id"]]
        parts.append(f"SLOT {s['slot']}  type={s['type']}  level={s['level']}  difficulty={s['difficulty']}\nSKILL: {sk['label']} - {sk['desc']}\nEXCERPT:\n{s['text'][:qcfg['chunk_max_chars']]}")
    return FORMAT + "\n\n" + RULES + "\n\n" + "\n\n---\n\n".join(parts)


# ------------------------------------------------------------------ 3. validation (code decides)
def run_code(code, expected, timeout=5):
    if UNSAFE_RX.search(code): return None, "not executed (uses a blocked call)"
    try:
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=timeout, cwd=td, env={})
    except subprocess.TimeoutExpired:
        return False, "code timed out"
    if r.returncode != 0: return False, "code raised an error: " + r.stderr.strip().splitlines()[-1][:120] if r.stderr.strip() else "code failed"
    got = "\n".join(x.rstrip() for x in r.stdout.strip().splitlines()); exp = "\n".join(x.rstrip() for x in str(expected).strip().splitlines())
    return got == exp, f"ran it: printed {got[:80]!r}"


SLUG = re.compile(r"[a-z][a-z0-9_]*")


def check_ids(crit):
    return [f"{c['id']}.{k['id']}" for c in crit for k in c["checks"]]


def _check_written(q):
    """the marking guide must be well-formed AND self-consistent: strong earns every check, weak none, middle some."""
    crit, ex = q.get("criteria"), q.get("examples")
    if not (isinstance(crit, list) and 2 <= len(crit) <= 3): return ["explain needs 2-3 criteria"]
    for c in crit:
        if not (isinstance(c, dict) and SLUG.fullmatch(str(c.get("id", ""))) and str(c.get("rubric", "")).strip() and isinstance(c.get("checks"), list) and len(c["checks"]) == 2):
            return ["each criterion needs an id, a rubric line and exactly 2 checks"]
        for k in c["checks"]:
            if not (isinstance(k, dict) and SLUG.fullmatch(str(k.get("id", ""))) and str(k.get("earns", "")).strip() and str(k.get("not_enough", "")).strip()):
                return ["each check needs an id, 'earns' and 'not_enough'"]
    ids = check_ids(crit)
    if len(set(ids)) != len(ids) or len({c["id"] for c in crit}) != len(crit): return ["duplicate criterion or check ids"]
    if not (isinstance(ex, list) and all(isinstance(e, dict) for e in ex) and sorted(str(e.get("label")) for e in ex) == ["middle", "strong", "weak"]):
        return ["explain needs exactly the examples strong, middle and weak"]
    F = {e["label"]: set(map(str, e.get("found") or [])) for e in ex}
    if any(not f <= set(ids) for f in F.values()): return ["an example lists a check id that does not exist"]
    if F["strong"] != set(ids): return ["the strong example must earn every check"]
    if F["weak"]: return ["the weak example must earn no check"]
    if not (F["middle"] and F["middle"] < set(ids)): return ["the middle example must earn some but not all checks"]
    if any(len(str(e.get("answer", "")).split()) < 5 for e in ex): return ["an example answer is too short"]
    return []


def validate(q, slot, qc):
    """returns (reject_reasons, soft_flags, verified_by_execution)"""
    bad, flags, ver = [], [], 0
    typ = slot["type"]
    if not isinstance(q, dict): return ["reply item is not an object"], [], 0
    if isinstance(q.get("options"), list):      # models often write "A) text"; the app adds the letter itself
        q["options"] = [re.sub(r"^\(?[A-Fa-f][\).:]\s+", "", str(o)).strip() for o in q["options"]]
    if q.get("skip"): return [f"model skipped: {str(q['skip'])[:80]}"], [], 0
    if q.get("type") != typ: bad.append(f"type {q.get('type')!r} != slot type {typ!r}")
    stem = str(q.get("question") or "").strip()
    if len(stem.split()) < 4: bad.append("question too short")
    if REF_RX.search(stem): bad.append("question refers to the source text")
    quote = norm(q.get("support_quote"))
    if not quote: bad.append("no supporting quote")
    elif not quote_in(q.get("support_quote"), slot["text"]): bad.append("supporting quote is not verbatim in the chunk")
    opts, ans = q.get("options") or [], q.get("answer")
    if typ in ("mcq", "multi_select"):
        n = 4 if typ == "mcq" else 5
        if not isinstance(opts, list) or len(opts) != (4 if typ == "mcq" else 5):
            bad.append(f"{typ} needs {n} options")
        else:
            on = [norm(o) for o in opts]
            if len(set(on)) != len(on): bad.append("duplicate options")
            if any(re.search(r"\b(all|none) of the above\b", o) for o in on): bad.append("'all/none of the above' option")
            letters = "ABCDEF"[:len(opts)]
            good = [str(a).strip().upper() for a in (ans if isinstance(ans, list) else [ans])]
            if not good or any(g not in letters for g in good): bad.append("answer letter not among the options")
            elif typ == "mcq" and len(good) != 1: bad.append("mcq needs exactly one correct option")
            elif typ == "multi_select" and not 2 <= len(set(good)) <= 3: bad.append("multi_select needs 2-3 correct options")
            else:
                cor = [opts[letters.index(g)] for g in good]
                if any(len(norm(c)) >= 5 and norm(c) in norm(stem) for c in cor): bad.append("answer text appears in the question")
                if typ == "mcq":
                    ln = sorted(len(norm(o)) for o in opts)
                    if len(norm(cor[0])) == ln[-1] and ln[-1] >= 1.5 * ln[len(ln) // 2]: flags.append("correct option is much longer than the others")
    elif typ in ("fill_blank", "short_answer"):
        acc = [str(a).strip() for a in (ans if isinstance(ans, list) else [ans]) if str(a).strip()]
        if not acc: bad.append("no accepted answers")
        else:
            if any(len(a.split()) > 4 for a in acc): bad.append("accepted answer longer than 4 words")
            if typ == "fill_blank" and len(re.findall(r"_{3,}", stem)) != 1: bad.append("fill_blank needs exactly one blank (____)")
            if not any(norm(a) in norm(slot["text"]) for a in acc): flags.append("answer not found in the chunk")
            if typ == "short_answer" and any(len(norm(a)) >= 5 and norm(a) in norm(stem) for a in acc): bad.append("answer text appears in the question")
    elif typ == "code_trace":
        code, exp = str(q.get("code") or ""), q.get("answer")
        if not code.strip() or exp in (None, ""): bad.append("code_trace needs code and answer")
        elif len(code.splitlines()) > 14: bad.append("code longer than 14 lines")
        elif not qc["run_code"]: flags.append("code not executed (run_code=false)")
        elif str(q.get("language", "python")).lower() != "python": flags.append("code not executed (not Python)")
        else:
            ok, msg = run_code(code, exp)
            if ok is None: flags.append(msg)
            elif ok is False: bad.append("code output does not match the key (" + msg + ")")
            else: ver = 1
    elif typ == "explain":
        bad += _check_written(q)
    if q.get("level") and q["level"] != slot["level"]: flags.append("level changed by model")
    return bad, flags, ver


def to_row(q, slot, bad, flags, ver, model):
    typ = slot["type"]
    ans = q.get("answer") if isinstance(q, dict) else None
    return dict(question_id=slot["slot"], skill_id=slot["skill_id"], unit_id=slot["unit_id"], chunk_id=slot["chunk_id"], type=typ, level=slot["level"],
                difficulty=slot["difficulty"], grading="auto" if typ in AUTO else "rubric", question=str(q.get("question", "")).strip() if isinstance(q, dict) else "",
                code=str(q.get("code", "")) if isinstance(q, dict) and typ == "code_trace" else "",
                options=json.dumps(q.get("options") or [], ensure_ascii=False) if isinstance(q, dict) else "[]",
                answer=json.dumps(ans, ensure_ascii=False), key_points="[]",
                model_answer="", written=json.dumps({"criteria": q.get("criteria"), "examples": q.get("examples")}, ensure_ascii=False) if isinstance(q, dict) and typ == "explain" else "", ref_title=slot.get("ref_title", ""), ref_url=slot.get("ref_url", ""), rationale=str(q.get("rationale", "")) if isinstance(q, dict) else "",
                support_quote=str(q.get("support_quote", "")).strip() if isinstance(q, dict) else "", verified_by_execution=ver, flags="; ".join(flags),
                reject_reason="; ".join(bad), check_agree="", blind_correct="", model=model)


def ask_json(llm, key, system, user, model=None):
    """one model call that must return a JSON list; an unusable reply is reported and discarded, never silently treated as 'waiting'"""
    raw = llm.ask(key, system, user, model=model)
    if raw is None: return None
    resp = parse_json(raw)
    if not isinstance(resp, list):
        print(f"  {key}: reply is not a valid JSON list ({len(raw)} chars, starts: {raw[:100]!r}) -> discarded; it will be asked again on the next run")
        getattr(llm, "discard", lambda k: None)(key); return None
    return resp


def generate(slots, SK, llm, cfg):
    qc = cfgq(cfg); rows = []; pend = 0
    for bi in range(0, len(slots), qc["per_prompt"]):
        batch = slots[bi:bi + qc["per_prompt"]]
        resp = ask_json(llm, f"q_batch{bi // qc['per_prompt']:03d}", SYS, make_prompt(batch, SK, qc))
        if resp is None: pend += 1; continue
        got = {x.get("slot"): x for x in resp if isinstance(x, dict)}
        for s in batch:
            q = got.get(s["slot"])
            if q is None: rows.append(to_row({}, s, ["no reply for this slot"], [], 0, llm.model or llm.provider)); continue
            rows.append(to_row(q, s, *validate(q, s, qc), llm.model or llm.provider))
    return rows, pend


def dedup(rows, thr):
    ok = [r for r in rows if not r["reject_reason"]]
    tf = Tfidf([r["question"] for r in ok] or [""]); seen = {}
    for r in ok:
        v = tf.vec(r["question"]); prev = seen.setdefault(r["skill_id"], [])
        if any(tf.cos(v, p) > thr for p in prev): r["reject_reason"] = "near-duplicate of another question for this skill"
        else: prev.append(v)


# ------------------------------------------------------------------ 4. second-model answerability check
def _same(a, b, typ, accepted=None):
    if typ == "mcq": return str(a).strip().upper()[:1] == str(b).strip().upper()[:1]
    if typ == "multi_select":
        f = lambda x: sorted({str(i).strip().upper() for i in (x if isinstance(x, list) else [x])})
        return f(a) == f(b)
    if typ in ("fill_blank", "short_answer"):
        f = lambda x: re.sub(r"\(\)|[.,;:!?]+$", "", norm(x)).strip()
        acc = {f(x) for x in (b if isinstance(b, list) else [b])}; g = f(a)
        return g in acc or (len(g.split()) <= 8 and any(len(x) >= 4 and re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", g) for x in acc))
    return norm(a) == norm(b)


def check(rows, text, llm, blind=False, per=4):
    todo = [r for r in rows if not r["reject_reason"] and r["type"] in AUTO]
    col, tag = ("blind_correct", "qblind") if blind else ("check_agree", "qcheck")
    for bi in range(0, len(todo), per):
        batch = todo[bi:bi + per]; parts = []
        for r in batch:
            o = json.loads(r["options"]); body = r["question"] + (("\n" + (r["code"] or "")) if r["code"] else "")
            if o: body += "\n" + "\n".join(f"{'ABCDEF'[i]}. {x}" for i, x in enumerate(o))
            ex = "" if blind else "\nEXCERPT:\n" + text.get(r["chunk_id"], "")[:1400]
            parts.append(f"ID {r['question_id']}  type={r['type']}\nQUESTION: {body}{ex}")
        ask = ("Answer each question" + (" using ONLY its excerpt." if not blind else " from your own knowledge.") +
               " mcq -> one letter; multi_select -> list of letters; fill_blank/short_answer -> the short answer string; code_trace -> exactly what the program prints. "
               'Return JSON [{"id": str, "answer": ...}].\n\n' + "\n\n---\n\n".join(parts))
        resp = ask_json(llm, f"{tag}_batch{bi // per:03d}", SYS, ask, model=getattr(llm, "check_model", "") or None)
        if resp is None: continue
        got = {x.get("id"): x.get("answer") for x in resp if isinstance(x, dict)}
        for r in batch:
            if r["question_id"] in got:
                r[col] = int(_same(got[r["question_id"]], json.loads(r["answer"]), r["type"]))


def check_written(rows, llm, per=1):
    """a second model marks the 3 example answers with the guide (labels hidden, order shuffled); the guide is consistent only if it reproduces the intended scores."""
    todo = [r for r in rows if not r["reject_reason"] and r["type"] == "explain"]
    for bi in range(0, len(todo), per):
        batch, parts, want = todo[bi:bi + per], [], {}
        for r in batch:
            w = json.loads(r["written"]); order = list(w["examples"]); random.Random(r["question_id"]).shuffle(order)
            want[r["question_id"]] = {f"X{i + 1}": set(map(str, e.get("found") or [])) for i, e in enumerate(order)}
            checks = "\n".join(f"- {c['id']}.{k['id']}: EARNS: {k['earns']}  | NOT ENOUGH: {k['not_enough']}" for c in w["criteria"] for k in c["checks"])
            parts.append(f"ID {r['question_id']}\nTASK: {r['question']}\nCHECKS:\n{checks}\nANSWERS:\n" + "\n".join(f"X{i + 1}: {e['answer']}" for i, e in enumerate(order)))
        ask = ("You mark written answers with a marking guide. For each ID and each answer X1..X3 list the check ids the answer EARNS: a check is earned only if the answer clearly "
               "contains what 'EARNS' describes and is not just the 'NOT ENOUGH' near-miss. Return JSON "
               '[{"id": str, "found": {"X1": [check ids], "X2": [...], "X3": [...]}}].\n\n' + "\n\n---\n\n".join(parts))
        resp = ask_json(llm, f"qcheckw_batch{bi // per:03d}", SYS, ask, model=getattr(llm, "check_model", "") or None)
        if resp is None: continue
        got = {x.get("id"): x.get("found") for x in resp if isinstance(x, dict)}
        for r in batch:
            g = got.get(r["question_id"])
            if isinstance(g, dict): r["check_agree"] = int(all(set(map(str, g.get(k) or [])) == v for k, v in want[r["question_id"]].items()))


def finalize(rows):
    for r in rows:
        if r["reject_reason"]: r["status"] = "rejected"
        elif r["flags"] or r["check_agree"] == 0: r["status"] = "needs_review"
        elif r["check_agree"] == "": r["status"] = "unchecked"
        else: r["status"] = "ready"


# ------------------------------------------------------------------ 5. report
def report(P, info, work):
    L = ["# Question bank report", ""]
    n = len(P); L.append(f"Questions written: **{n}**  |  " + "  |  ".join(f"{k}: {v}" for k, v in P.status.value_counts().items()))
    L.append("\nStatus meaning: `ready` = passed every code check and the second-model check; `unchecked` = passed code checks, no second-model reply yet; "
             "`needs_review` = a soft flag or the second model disagreed with the key; `rejected` = failed a hard check (see questions_rejected.csv).\n")
    a = P[P.status != "rejected"]
    L.append("## Mix (non-rejected)\n"); 
    for c in ("type", "level", "difficulty"): L.append(f"- {c}: " + ", ".join(f"{k} {v}" for k, v in a[c].value_counts().items()))
    ck = P[P.check_agree.isin([0, 1])]
    if len(ck):
        k = int(ck.check_agree.sum()); lo, hi = wilson(k, len(ck))
        L.append(f"\n## Answerability\nSecond model, given only the excerpt, matched the key on {k}/{len(ck)} auto-graded questions ({k / len(ck):.0%}, 95% CI {lo:.0%}-{hi:.0%}).")
    bl = P[P.blind_correct.isin([0, 1])]
    if len(bl): L.append("Closed-book (no excerpt) correct rate by difficulty: " + ", ".join(f"{d} {g.blind_correct.mean():.0%} (n={len(g)})" for d, g in bl.groupby("difficulty")) + "  <- 'hard' items most solvable without the text are too easy or guessable.")
    ct = P[P.type == "code_trace"]
    if len(ct): L.append(f"\n## Code\n{int(ct.verified_by_execution.sum())}/{len(ct)} code_trace questions were executed and their printed output matched the key.")
    rj = P[P.status == "rejected"].reject_reason.str.split("; ").explode().str.replace(r"\(.*\)", "", regex=True).value_counts()
    if len(rj): L.append("\n## Why questions were rejected\n" + "\n".join(f"- {v} x {k}" for k, v in rj.items()))
    by = P.groupby("skill_id").status.value_counts().unstack(fill_value=0)
    T = info.merge(by, left_on="skill_id", right_index=True, how="left").fillna(0)
    for c in ("ready", "unchecked", "needs_review", "rejected"):
        if c not in T: T[c] = 0
    thin = T[(T.target == 0)]; low = T[(T.target > 0) & (T.ready + T.unchecked < T.target * 0.6)]
    L.append(f"\n## Coverage\n{int((T.ready + T.unchecked > 0).sum())} of {len(T)} skills have at least one usable question.")
    if len(thin): L.append("\nSkills with NO usable text (no questions generated; fix the data, do not pad): " + ", ".join(thin.skill_id))
    if len(low): L.append("\nSkills where fewer than 60% of the planned questions survived: " + ", ".join(low.skill_id))
    L.append("\n## Per skill\n\n| skill | units | chunks | words | planned | ready | unchecked | needs_review | rejected |\n|---|---|---|---|---|---|---|---|---|")
    for r in T.itertuples(): L.append(f"| {r.skill_id} | {r.units} | {r.chunks} | {r.words} | {r.target} | {int(r.ready)} | {int(r.unchecked)} | {int(r.needs_review)} | {int(r.rejected)} |")
    (Path(work) / "questions_report.md").write_text("\n".join(L) + "\n", encoding="utf8")
    return T


# ------------------------------------------------------------------ main command
def questions(domain_dir, work, units_path=None, chunks_path=None, blind=False, accept_ready=False, only=None):
    cfg = gb.load_config(domain_dir); d = cfg["_dir"]
    SK = gb.load_skills(d)
    units = gb.read_table(cfg["source"]["units"], d, gb.UNIT_COLS, units_path)
    ch = gb.read_table(cfg["source"].get("chunks"), d, gb.CHUNK_COLS, chunks_path)
    slots, info, text = build_slots(cfg, SK, units, ch, set(only) if only else None)
    print(f"plan: {len(slots)} question slots for {int((info.target > 0).sum())} of {len(info)} skills "
          f"(skills without usable text: {int((info.target == 0).sum())})")
    llm = LLM(cfg, work)
    rows, pend = generate(slots, SK, llm, cfg)
    if pend: llm.report(); print(f"{pend} generation batch(es) still waiting: write their replies, then re-run."); return rows
    dedup(rows, cfgq(cfg)["dup_threshold"])
    check(rows, text, llm)
    check_written(rows, llm)
    if blind: check(rows, text, llm, blind=True)
    finalize(rows)
    P = pd.DataFrame(rows)
    P.to_csv(Path(work) / "questions_proposed.csv", index=False)
    P[P.status == "rejected"].to_csv(Path(work) / "questions_rejected.csv", index=False)
    report(P, info, work)
    llm.report()
    print(P.status.value_counts().to_dict(), "-> questions_proposed.csv, questions_rejected.csv, questions_report.md")
    if accept_ready:
        R = P[P.status == "ready"].drop(columns=["reject_reason", "check_agree", "blind_correct"])
        R.to_csv(d / "questions.csv", index=False); print(f"{len(R)} ready questions written to {d / 'questions.csv'}")
    return rows


# ------------------------------------------------------------------ blinded human audit
CRIT = ["supported_by_source", "unambiguous", "tests_this_skill"]


def qsample(domain_dir, work, n=40, seed=7, decoy_share=0.2):
    cfg = gb.load_config(domain_dir); SK = gb.load_skills(cfg["_dir"]); rng = random.Random(seed)
    P = pd.read_csv(Path(work) / "questions_proposed.csv").fillna("")
    P = P[P.status != "rejected"]
    if not len(P): raise SystemExit("no questions to audit")
    pick = P.groupby("type", group_keys=False).apply(lambda g: g.sample(min(len(g), max(1, round(n * len(g) / len(P)))), random_state=seed)).head(n)
    ids = list(SK); rows, key = [], []
    text = {}
    try:
        ch = gb.read_table(cfg["source"].get("chunks"), cfg["_dir"], gb.CHUNK_COLS, str(Path(work) / "content.db") if (Path(work) / "content.db").exists() else None)
        text = dict(zip(ch.chunk_id.astype(str), ch.text.fillna("").astype(str)))
    except Exception: pass
    for i, r in enumerate(pick.sample(frac=1, random_state=seed).itertuples()):
        decoy = rng.random() < decoy_share
        shown = rng.choice([s for s in ids if s != r.skill_id]) if decoy else r.skill_id
        o = json.loads(r.options)
        rows.append(dict(audit_id=f"A{i + 1:03d}", skill=f"{SK[shown]['label']} - {SK[shown]['desc']}", question=r.question + (("\n" + r.code) if r.code else ""),
                         options=" | ".join(f"{'ABCDEF'[j]}. {x}" for j, x in enumerate(o)), answer_key=(r.answer if r.type != "explain" else "RUBRIC: " + " | ".join(c["rubric"] for c in json.loads(r.written)["criteria"]) + " ;; STRONG: " + [e for e in json.loads(r.written)["examples"] if e["label"] == "strong"][0]["answer"]),
                         support_quote=r.support_quote, source_excerpt=text.get(r.chunk_id, "")[:1200], **{c: "" for c in CRIT}, notes=""))
        key.append(dict(audit_id=f"A{i + 1:03d}", question_id=r.question_id, kind="decoy" if decoy else "real", type=r.type, status=r.status))
    pd.DataFrame(rows).to_csv(Path(work) / "question_audit_sheet.csv", index=False)
    pd.DataFrame(key).to_csv(Path(work) / "question_audit_key.csv", index=False)
    return len(rows) - sum(k["kind"] == "decoy" for k in key), sum(k["kind"] == "decoy" for k in key)


def _kappa2(a, b):
    n = len(a)
    if not n: return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n; pa, pb = sum(a) / n, sum(b) / n; pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def qscore(work, label_files):
    key = pd.read_csv(Path(work) / "question_audit_key.csv"); per = []
    for f in label_files:
        L = pd.read_csv(f).fillna("")
        for c in CRIT:
            L[c] = pd.to_numeric(L[c], errors="coerce")
            if L[c].isna().any() or not L[c].isin([0, 1]).all(): raise SystemExit(f"{f}: column {c} must be 0 or 1 for every row")
        m = key.merge(L[["audit_id"] + CRIT], on="audit_id"); per.append(m.set_index("audit_id")[CRIT])
        real, dec = m[m.kind == "real"], m[m.kind == "decoy"]
        print(f"\n{f}: {len(real)} real questions, {len(dec)} decoys (question shown against a WRONG skill)")
        for c in CRIT:
            k = int(real[c].sum()); lo, hi = wilson(k, len(real)); print(f"  {c}: {k}/{len(real)} = {k / max(1, len(real)):.0%}  (95% CI {lo:.0%}-{hi:.0%})")
        if len(dec): print(f"  decoys wrongly marked 'tests_this_skill': {int(dec.tests_this_skill.sum())}/{len(dec)}  (should be ~0; if high, the labeller is rubber-stamping)")
        allp = real[CRIT].all(axis=1); lo, hi = wilson(int(allp.sum()), len(real)); print(f"  passes ALL three: {int(allp.sum())}/{len(real)} = {allp.mean():.0%} (95% CI {lo:.0%}-{hi:.0%})")
    if len(per) >= 2:
        j = per[0].join(per[1], lsuffix="_1", rsuffix="_2", how="inner")
        for c in CRIT: print(f"inter-labeller kappa on {c}: {_kappa2(j[c + '_1'].astype(int).tolist(), j[c + '_2'].astype(int).tolist()):.2f}")


# ------------------------------------------------------------------ export to the app's template folders (mcq + manual/written_response)
def _sc(v):
    if v is None: return "null"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return str(v)
    return json.dumps(str(v), ensure_ascii=False)        # a JSON string is a valid YAML double-quoted scalar


def dump_yaml(d, ind=0):
    pad, out = "  " * ind, []
    for k, v in d.items():
        if isinstance(v, dict) and v:
            out.append(f"{pad}{k}:"); out += dump_yaml(v, ind + 1)
        elif isinstance(v, dict): out.append(f"{pad}{k}: {{}}")
        elif isinstance(v, list) and v:
            out.append(f"{pad}{k}:")
            for it in v:
                if isinstance(it, dict):
                    sub = dump_yaml(it, ind + 1); out.append(f"{pad}- " + sub[0].lstrip()); out += sub[1:]
                else: out.append(f"{pad}- {_sc(it)}")
        elif isinstance(v, list): out.append(f"{pad}{k}: []")
        else: out.append(f"{pad}{k}: {_sc(v)}")
    return out


def _slug(x):
    return re.sub(r"[^a-z0-9_]+", "_", str(x).lower()).strip("_")


def export(domain_dir, work, out=None, map_csv=None, source=None, version=1):
    """accepted questions -> <out>/questions/mcq/<id>/{question,answer}.yaml + statement.md  and  <out>/questions/manual/<id>/{question,marking}.yaml + statement.md"""
    import datetime
    cfg = gb.load_config(domain_dir); d = cfg["_dir"]
    src = Path(source) if source else d / "questions.csv"
    if not src.exists(): raise SystemExit(f"{src} not found: accept questions first (python pipeline/run.py questions ... --accept-ready)")
    Qs = pd.read_csv(src).fillna("")
    out = Path(out) if out else d.parent.parent / "output" / d.name / "question_pack"
    mpath = Path(map_csv) if map_csv else d / "roadmap_map.csv"; mp = {}
    if mpath.exists():
        for r in pd.read_csv(mpath).fillna("").itertuples():
            mp[r.skill_id] = (str(r.roadmap_skill), str(r.roadmap_topic), str(getattr(r, "topic_label", "") or ""))
    else: print(f"no {mpath.name}: using our skill id as the app skill AND topic. Create it (columns skill_id,roadmap_skill,roadmap_topic[,topic_label]) to match data/seed/roadmap.")
    SK = gb.load_skills(d); cnt, nm, manifest, skipped = {}, 0, [], {}
    today = datetime.date.today().isoformat()
    for r in Qs.itertuples():
        kind = "mcq" if r.type == "mcq" else "manual" if r.type == "explain" else None
        if kind is None: skipped[r.type] = skipped.get(r.type, 0) + 1; continue
        sk, tp, lab = mp.get(r.skill_id, (r.skill_id, r.skill_id, ""))
        lab = lab or tp.replace("_", " ").capitalize(); key = (kind, sk, tp); cnt[key] = cnt.get(key, 0) + 1; n = cnt[key]
        refs = [{"name": r.ref_title or r.ref_url, "url": r.ref_url}] if str(r.ref_url).startswith("http") else []
        if kind == "mcq":
            opts = json.loads(r.options); ans = str(json.loads(r.answer)).strip().upper()
            if len(opts) != 4 or ans not in "ABCD" or not ans: print("skip (needs 4 options and one letter):", r.question_id); continue
            ci = "ABCD".index(ans); correct = opts[ci]; others = [o for j, o in enumerate(opts) if j != ci]
            t = nm % 4; nm += 1                                   # rotate the right answer through A..D so it is not always first
            new = others[:t] + [correct] + others[t:]
            qid = f"mcq-{_slug(sk)}-{_slug(tp)}-{n:02d}"; title = f"{lab} · Question {n:02d}"; folder = out / "questions" / "mcq" / qid
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "statement.md").write_text(f"# {title}\n\n{r.question}\n\n" + "\n".join(f"- **{'ABCD'[i]}** — {o}" for i, o in enumerate(new)) + "\n", encoding="utf8")
            (folder / "question.yaml").write_text("\n".join(dump_yaml(dict(id=qid, type="mcq", version=version, title=title, skill=sk, topic=tp, software="mcq", references=refs,
                                  files={"statement": "statement.md"}, options=[{"id": "ABCD"[i], "text": o} for i, o in enumerate(new)]))) + "\n", encoding="utf8")
            (folder / "answer.yaml").write_text("\n".join(dump_yaml(dict(correct_option_id="ABCD"[t], explanation=r.rationale))) + "\n", encoding="utf8")
        else:
            w = json.loads(r.written)
            qid = f"manual-{_slug(sk)}-{_slug(tp)}-{n:02d}"; title = f"{lab} · Task {n:02d}"; folder = out / "questions" / "manual" / qid
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "statement.md").write_text(f"# {title}\n\n{r.question}\n\n## Reviewer rubric\n\n" + "\n".join(f"- {c['rubric']}" for c in w["criteria"]) + "\n", encoding="utf8")
            (folder / "question.yaml").write_text("\n".join(dump_yaml(dict(id=qid, type="written_response", version=version, title=title, skill=sk, topic=tp, software="manual",
                                  references=refs, files={"statement": "statement.md"}))) + "\n", encoding="utf8")
            crit = [dict(id=c["id"], rubric=c["rubric"], checks=[dict(id=f"{c['id']}.{k['id']}", earns=k["earns"], not_enough=k["not_enough"]) for k in c["checks"]]) for c in w["criteria"]]
            ex = [dict(label=e["label"], answer=e["answer"], found=list(e.get("found") or [])) for e in w["examples"]]
            head = ["# The marking guide of a written task. Drafted by the pipeline; a person must review the checks and the example scores.",
                    f"# Source question: {r.question_id} (model: {r.model})."]
            (folder / "marking.yaml").write_text("\n".join(head + dump_yaml(dict(version=version, status="draft",
                  note=f"Draft generated by the pipeline on {today}. The checks and the example scores are not yet reviewed by a person.", criteria=crit, examples=ex))) + "\n", encoding="utf8")
        manifest.append(dict(id=qid, kind=kind, skill=sk, topic=tp, our_skill=r.skill_id, question_id=r.question_id, folder=str(folder.relative_to(out))))
    M = pd.DataFrame(manifest); out.mkdir(parents=True, exist_ok=True); M.to_csv(out / "export_manifest.csv", index=False)
    print(f"exported {len(M)} questions ({int((M.kind == 'mcq').sum())} mcq, {int((M.kind == 'manual').sum())} manual) -> {out}")
    if skipped: print("not exported (no template yet):", skipped)
    few = sorted((sk, tp, c) for (k, sk, tp), c in cnt.items() if k == "mcq" and c < 3)
    if few: print("WARNING: the app wants >= 3 mcq per topic; fewer here:", ", ".join(f"{sk}/{tp} ({c})" for sk, tp, c in few))
    return M
