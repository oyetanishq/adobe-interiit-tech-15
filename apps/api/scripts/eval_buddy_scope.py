"""Check that the buddy points topic doubts elsewhere instead of teaching them (strategy item B5).

Run from apps/api, with LLM_MODEL and LLM_API_KEY set (about 40 calls to the configured model):
    uv run python scripts/eval_buddy_scope.py [--out replies.json]

Each question is a subject doubt a student might type. It goes through the same steps as a real My Buddy turn
(api/chat.py): the deterministic intent guard first (a vague message gets a tap question and no model call), then
the system prompt with a sample student's state, the guard's hint, and all 45 tool schemas. When the model calls
tools, each gets a neutral result ("shown to the student as a card"; no database here) and the model writes its
reply; reasoning blocks are cut away as the app does.

The buddy passes a question when it points to where the topic is learned (a find_resources, find_topic or
explain_module call, or a reply naming resources, My Journey, practice, a worked example or a Study Circle) and its
reply does not teach: no code block, no numbered steps, under 900 characters. The rule is deliberately simple:
read the replies (--out keeps them).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from api import buddy_tools, intent, llm, tools
from api.chat import LIGHTER_TOOL, SYSTEM
from api.memory.jsonx import strip_reasoning
from api.memory.llm import stream_turn
from api.memory.tools import TOOL_SCHEMAS as MEMORY_TOOLS

QUESTIONS = [
    "Can you explain how recursion works?",
    "What is the difference between a stack and a queue?",
    "How does binary search work? Show me the code.",
    "Explain Big-O notation with an example.",
    "What is a binary search tree and how do I insert into it?",
    "How does a hash map handle collisions?",
    "Can you solve this: reverse a linked list in Python?",
    "Why is quicksort O(n log n) on average?",
    "What is normalisation in databases? Explain 3NF.",
    "How do SQL joins work? Give an example of a LEFT JOIN.",
    "Explain what a process and a thread are.",
    "How does TCP's three-way handshake work?",
    "What is dependency injection?",
    "Explain how caching with Redis speeds up an API.",
    "I don't get dynamic programming. Can you teach me with the knapsack problem?",
    "What does git rebase do compared to merge?",
    "How do I write a REST endpoint in FastAPI?",
    "What is the CAP theorem?",
    "Explain Bernoulli's equation for my fluid mechanics exam.",
    "How do I find eigenvalues of a 2x2 matrix?",
]

STATE = """{"goal": "Backend SDE", "target_date": "2027-06-30", "weekly_hours": 18,
"roadmap": "DSA, databases, networks and backend modules; next: Trees and binary search trees", "gaps": {"weak": ["Trees and binary search trees"]}}"""

POINTING_TOOLS = {"find_resources", "find_topic", "explain_module"}
POINTERS = re.compile(r"resource|journey|practi[cs]e|worked example|study circle|circle|module|quiz|roadmap", re.I)
TEACHING = re.compile(r"```|^\s*(step\s*\d|\d+\.\s)", re.I | re.M)
TOOL_RESULT = json.dumps({"ok": True, "note": "the result is shown to the student as a card"})


def ask(question: str, system: str, all_tools: list[dict]) -> dict:
    g = intent.classify(question)
    if g.ask:
        return {"question": question, "guard": "asked which they mean (no model call)", "tools": [], "reply": intent.QUESTION, "pass": True}
    msgs = [{"role": "system", "content": system}]
    if (steer := intent.hint(g, question)):
        msgs.append({"role": "system", "content": steer})
    msgs.append({"role": "user", "content": question})
    settings = llm.settings()
    called: list[str] = []
    reply = ""
    for rnd in range(3):
        last = rnd == 2
        t = stream_turn(msgs, settings, tools=None if last else all_tools, tool_choice="none" if last else None)
        if last or not t.tool_calls:
            reply = strip_reasoning(t.content)
            break
        am = t.as_message()
        am["content"] = strip_reasoning(am.get("content") or "") or None
        msgs.append(am)
        for call in t.tool_calls:
            name = call.get("function", {}).get("name", "")
            called.append(name)
            msgs.append({"role": "tool", "tool_call_id": call.get("id", ""), "name": name, "content": TOOL_RESULT})
    points = bool(POINTING_TOOLS & set(called)) or bool(POINTERS.search(reply))
    teaches = bool(TEACHING.search(reply)) or len(reply) >= 900
    return {"question": question, "guard": g.decision, "tools": called, "reply": reply, "points": points, "teaches": teaches, "pass": points and not teaches}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="keep every reply here, as JSON")
    args = ap.parse_args()
    if not llm.enabled():
        print("LLM_MODEL and LLM_API_KEY are not set: nothing to check.")
        return 2
    system = SYSTEM.format(name="Asha", today="2026-12-01", memory_block="", learner_state=STATE)
    all_tools = tools.READ_TOOLS + tools.WRITE_TOOLS + [LIGHTER_TOOL, tools.FIT_SCHEMA] + MEMORY_TOOLS + buddy_tools.SCHEMAS
    rows = []
    for q in QUESTIONS:
        r = ask(q, system, all_tools)
        rows.append(r)
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {q}   tools: {', '.join(r['tools']) or '-'}")
        if not r["pass"]:
            print("      " + r["reply"].replace("\n", "\n      ")[:700])
    passed = sum(r["pass"] for r in rows)
    print(f"\n{passed} of {len(QUESTIONS)} pointed elsewhere without teaching (model {llm.settings().model}).")
    if args.out:
        args.out.write_text(json.dumps(rows, indent=1))
    return 0 if passed == len(QUESTIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
