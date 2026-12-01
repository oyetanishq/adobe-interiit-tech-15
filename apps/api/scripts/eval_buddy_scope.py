"""Check that the buddy points topic doubts elsewhere instead of teaching them (strategy item B5).

Run from apps/api, with LLM_MODEL and LLM_API_KEY set (it makes 20 calls to the configured model):
    uv run python scripts/eval_buddy_scope.py

Each question is a subject doubt a student might type. The buddy passes a question when its reply names a place
where the topic is learned (My Journey, practice, a worked example, Study Circles) and does not contain a worked
solution: no code block and no step-by-step explanation. The check is deliberately simple; read the FAIL replies.
"""

from __future__ import annotations

import re
import sys

from api import llm
from api.chat import SYSTEM
from api.memory.llm import chat_once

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

POINTERS = re.compile(r"journey|practi[cs]e|worked example|study circle|circle|module|quiz|roadmap", re.I)
TEACHING = re.compile(r"```|^\s*(step\s*\d|\d+\.\s)", re.I | re.M)


def main() -> int:
    if not llm.enabled():
        print("LLM_MODEL and LLM_API_KEY are not set: nothing to check.")
        return 2
    system = SYSTEM.format(name="Asha", today="2026-12-01", memory_block="", learner_state=STATE)
    failed = 0
    for q in QUESTIONS:
        reply = chat_once([{"role": "system", "content": system}, {"role": "user", "content": q}], llm.settings(), temperature=0.0)
        ok = bool(POINTERS.search(reply)) and not TEACHING.search(reply) and len(reply) < 900
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {q}")
        if not ok:
            print("      " + reply.replace("\n", "\n      ")[:700])
    print(f"\n{len(QUESTIONS) - failed} of {len(QUESTIONS)} pointed elsewhere without teaching.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
