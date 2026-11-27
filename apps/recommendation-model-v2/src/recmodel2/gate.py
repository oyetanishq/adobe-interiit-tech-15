"""The gate on the quiz bank, after ALCE (Gao et al., EMNLP 2023).

ALCE scores text that cites its sources on citation recall (is every statement supported by what it
cites) and citation precision (is every citation needed), next to correctness, because quoting a
source well does not make an answer right. Here the "statement" is a question's keyed answer and
the citation is the one passage it quotes, so:

    code checks        the quote is in the passage, four distinct options, one key (bank.py)
    citation recall    share of judged questions whose quote, read alone, supports the keyed answer
    citation precision the same number here: each question cites exactly one passage, so a citation
                       that does not support the answer is the only way to be imprecise
    key agreement      share of questions where a judge who sees no key and no passage picks the keyed option

A question that fails a code check stops the build. A question a judge marked unsupported, or
answered differently, is held: it stays in the graph for review but no quiz serves it.

Judgements are files, so a run by a model or by a person is kept and can be checked:
    seed/quiz/judgements/support.jsonl       {"item_id", "supported": true|false, "reason", "judge"}
    seed/quiz/judgements/closed_book.jsonl   {"item_id", "picked": 0..3, "judge"}
"""

from __future__ import annotations

import json
from pathlib import Path

from . import bank
from .llm import Complete, parse_json

SUPPORT_SYSTEM = (
    "You check whether a quoted passage supports an answer to a quiz question. Use only the quote. "
    "Reply with JSON only: {\"supported\": true or false, \"reason\": \"one sentence\"}. "
    "Say true only when the quote, read alone, is enough to show that the proposed answer is correct."
)
CLOSED_SYSTEM = (
    "You answer a multiple-choice question from your own knowledge. "
    "Reply with JSON only: {\"picked\": the index of the best option, counting from 0}."
)


def export(items: list[bank.Item], out_dir: Path) -> None:
    """Write what each judge may see. The closed-book judge gets no key and no passage."""
    out_dir.mkdir(parents=True, exist_ok=True)
    closed = [json.dumps({"item_id": it.item_id, "stem": it.stem, "options": list(it.options)}, ensure_ascii=False) for it in items]
    support = [
        json.dumps({"item_id": it.item_id, "stem": it.stem, "proposed_answer": it.options[it.answer], "quote": it.quote}, ensure_ascii=False) for it in items
    ]
    (out_dir / "closed_book_input.jsonl").write_text("\n".join(closed) + "\n")
    (out_dir / "support_input.jsonl").write_text("\n".join(support) + "\n")


def _read(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                out[record["item_id"]] = record
    return out


def load_judgements(folder: Path) -> dict[str, dict]:
    """item id -> {"supported": bool | None, "picked": int | None, ...}"""
    support, closed = _read(folder / "support.jsonl"), _read(folder / "closed_book.jsonl")
    out: dict[str, dict] = {}
    for item_id in sorted(set(support) | set(closed)):
        s, c = support.get(item_id, {}), closed.get(item_id, {})
        out[item_id] = {
            "supported": s.get("supported"),
            "reason": s.get("reason", ""),
            "support_judge": s.get("judge", ""),
            "picked": c.get("picked"),
            "closed_judge": c.get("judge", ""),
        }
    return out


def held(items: list[bank.Item], judgements: dict[str, dict]) -> dict[str, str]:
    """Questions no quiz may serve, with the reason."""
    out: dict[str, str] = {}
    for it in items:
        j = judgements.get(it.item_id)
        if j is None:
            continue
        if j["supported"] is False:
            out[it.item_id] = "the quote does not support the keyed answer: " + (j["reason"] or "no reason given")
        elif j["picked"] is not None and j["picked"] != it.answer:
            out[it.item_id] = f"a judge without the key picked option {j['picked']}, the key is {it.answer}"
    return out


def report(items: list[bank.Item], passages: dict[str, bank.Passage], judgements: dict[str, dict], topic_levels: dict[str, set[int]] | None = None) -> dict:
    problems = bank.check_items(items, passages, topic_levels)
    support = [judgements[it.item_id]["supported"] for it in items if judgements.get(it.item_id, {}).get("supported") is not None]
    picked = [(judgements[it.item_id]["picked"], it.answer) for it in items if judgements.get(it.item_id, {}).get("picked") is not None]
    out_of_service = held(items, judgements)
    per_level: dict[str, dict] = {}
    for it in items:
        row = per_level.setdefault(f"{it.topic_id}@L{it.level}", {"written": 0, "served": 0})
        row["written"] += 1
        row["served"] += it.item_id not in out_of_service
    recall = round(sum(support) / len(support), 4) if support else None
    return {
        "questions": len(items),
        "code_problems": problems,
        "judged_for_support": len(support),
        "citation_recall": recall,
        "citation_precision": recall,  # one citation per question: see the module note
        "answered_closed_book": len(picked),
        "key_agreement": round(sum(1 for a, b in picked if a == b) / len(picked), 4) if picked else None,
        "held": out_of_service,
        "served": len(items) - len(out_of_service),
        "per_topic_level": dict(sorted(per_level.items())),
        "answer_positions": bank.answer_spread(items),
    }


def judge_with_model(items: list[bank.Item], complete: Complete, name: str) -> tuple[list[dict], list[dict]]:
    """Run both judgements with a model. Returns (support records, closed-book records).
    A reply that cannot be read is recorded as not judged, never as a pass."""
    support, closed = [], []
    for it in items:
        ask = json.dumps({"question": it.stem, "proposed_answer": it.options[it.answer], "quote": it.quote}, ensure_ascii=False)
        try:
            verdict = parse_json(complete(SUPPORT_SYSTEM, ask))
            support.append({"item_id": it.item_id, "supported": bool(verdict["supported"]), "reason": str(verdict.get("reason", "")), "judge": name})
        except (ValueError, KeyError, TypeError):
            pass
        ask = json.dumps({"question": it.stem, "options": list(it.options)}, ensure_ascii=False)
        try:
            choice = int(parse_json(complete(CLOSED_SYSTEM, ask))["picked"])
            if 0 <= choice < len(it.options):
                closed.append({"item_id": it.item_id, "picked": choice, "judge": name})
        except (ValueError, KeyError, TypeError):
            pass
    return support, closed


def write_judgements(folder: Path, support: list[dict], closed: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, records in (("support.jsonl", support), ("closed_book.jsonl", closed)):
        (folder / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sorted(records, key=lambda r: r["item_id"])))
