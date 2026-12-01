"""The buddy chat's deterministic intent guard (strategy B19; handoff F-074 and F-088).

Before the model sees a message, plain code guesses what kind of help it asks for, from two signals only:

- k_j = 1 when an approved trigger word or phrase for intent j is in the message (TRIGGERS below);
- v_j = 1 when the page the student opened the buddy from belongs to intent j (PAGES below).

    z_j = 1.5 * k_j + 0.5 * v_j          p = softmax(z) over the four intents

DISPATCH when the top p >= 0.70 and it leads the second by >= 0.25: the model gets a short hint naming the
intent and the tools that fit it. Otherwise CLARIFY. Some worked numbers (four intents, so a row with nothing is
0.25 each):

    one trigger, page agrees      z = (2, 0, 0, 0)     p_top = 0.71   DISPATCH
    one trigger, no page          z = (1.5, 0, 0, 0)   p_top = 0.60   CLARIFY
    triggers for two intents      z = (1.5, 1.5, 0, 0) p_top = 0.40   CLARIFY (a tie)

F-088 says ask a question only if it is worth it (value >= 0.10) and its answer could change what we do, and at
most once per flow. We use this practical proxy for "could change the action":

- at least two intents are plausible (z_j > 0), and
- either the message asks for a change (WRITE_WORDS: a plan-changing request), or two or more intents have
  their own trigger words (the request is split between different tools).

The value of the question is (1 - p_top) * weight, weight 1.0 for a change and 0.5 for a read; under CLARIFY
p_top < 0.70, so the value is at least 0.15 and the threshold holds whenever the rule above does. When CLARIFY does
not ask (one plausible intent, or nothing matched), the turn goes ahead as before with no intent hint: the system
prompt already asks the model for one short question when a request is vague and a read-only answer won't do.

Never twice in a row: when the buddy's last message in this conversation was a clarifying question, the next
message is its answer (a tapped option, or anything typed), and it is never answered with another question.

Two rules hold whatever the decision:
- "learn" never gets an explanation. Buddy is not a tutor: the hint says to point to where the topic is learned
  (My Journey modules and quiz, practice, a worked example on the Dashboard, Study Circles).
- "records" (grades, CGPA, backlogs, exam dates) is answered only from the verified record tools.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

INTENTS = ("learn", "plan", "compare", "records")

W_TRIGGER = 1.5
W_PAGE = 0.5
DISPATCH_P = 0.70
DISPATCH_MARGIN = 0.25
QUESTION_VALUE = 0.10  # F-088: ask only when the question is worth at least this
MAX_OPTIONS = 4

# Approved trigger words and phrases per intent, matched whole-word and case-blind. Keep them short and
# unambiguous: a word that fits two intents belongs to neither ("what is" is in no list: "what is my CGPA" is a
# record question, not a lesson).
TRIGGERS: dict[str, tuple[str, ...]] = {
    "learn": (
        "explain", "teach me", "solve", "doubt", "don't understand", "dont understand", "meaning of",
        "define", "definition of", "concept", "example of", "difference between",
    ),
    "plan": (
        "plan", "roadmap", "schedule", "deadline", "finish date", "reschedule", "lighter", "hours", "break",
        "postpone", "catch up", "behind", "what should i do", "do next", "learn next", "this week", "today",
    ),
    "compare": (
        "compare", "vs", "versus", "which is better", "better than", "switch", "instead of", "alternatives",
        "which elective", "which goal", "other goal", "should i choose", "pros and cons",
    ),
    "records": (
        "cgpa", "sgpa", "gpa", "grade", "grades", "backlog", "backlogs", "marks", "credits", "exam date",
        "exam dates", "transcript", "result", "results", "my courses", "this term", "semester courses",
    ),
}

# Words that ask for a change (a preview card), not just an answer
WRITE_WORDS: tuple[str, ...] = (
    "change", "move", "shift", "push", "postpone", "add", "remove", "drop", "set", "make it", "reschedule",
    "extend", "switch", "replace", "skip", "cancel", "update",
)

# The page the buddy was opened from (components/buddy/use-chat.ts pageFor labels), by intent
PAGES: dict[str, str] = {
    "Dashboard": "plan",
    "My Journey": "plan",
    "Practice quiz": "learn",
    "Hands-on task": "learn",
    "Playground": "learn",
    "Profile": "records",
    "Semester Planning": "records",
}

# What each tapped option says (the clarifying chips), and the hint the model gets for each intent
OPTION_LABEL = {
    "learn": "Where to learn a topic",
    "plan": "Check or change my plan",
    "compare": "Compare my options",
    "records": "My grades and record",
}
QUESTION = "Just so I help with the right thing: which of these do you mean?"

HINT = {
    "learn": (
        "The student wants to learn or understand a topic. You are not a tutor: do not explain, teach or solve it, "
        "not even briefly. Use find_topic, get_plan or explain_module to say where their roadmap covers it, and point "
        "them to that topic's modules and quiz in My Journey, its practice, a worked example on the Dashboard, or "
        "classmates in Study Circles."
    ),
    "plan": "The student is asking about their plan. Relevant tools: get_plan, get_progress, get_my_calendar, and the write tools (each makes a preview card they accept).",
    "compare": "The student wants to compare options. Relevant tools: compare_goals, list_goals, list_electives, get_mastery. Show the options side by side; never switch for them.",
    "records": "This is an academic-record question. Answer only from get_record, get_term_courses, get_course, get_calendar and cgpa_what_if; never do grade arithmetic yourself.",
}


def _pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"(?<![\w])(?:" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![\w])")


_TRIGGER_RE = {j: _pattern(ws) for j, ws in TRIGGERS.items()}
_WRITE_RE = _pattern(WRITE_WORDS)


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").split())


def triggers(message: str) -> dict[str, int]:
    """k_j: 1 when an approved trigger for intent j is in the message."""
    m = _norm(message)
    return {j: int(bool(_TRIGGER_RE[j].search(m))) for j in INTENTS}


def page_intent(page: dict[str, Any] | None) -> str | None:
    label = ((page or {}).get("label") or "").strip()
    return PAGES.get(label)


def wants_change(message: str) -> bool:
    return bool(_WRITE_RE.search(_norm(message)))


def softmax(z: dict[str, float]) -> dict[str, float]:
    top = max(z.values())
    e = {j: math.exp(v - top) for j, v in z.items()}
    s = sum(e.values())
    return {j: v / s for j, v in e.items()}


@dataclass
class Guard:
    decision: str  # dispatch | clarify
    intent: str | None  # the top intent on DISPATCH (or the one the student picked)
    p: dict[str, float]
    ask: bool = False  # CLARIFY and F-088 says the question is worth asking
    options: list[str] = field(default_factory=list)  # the intents offered as chips
    value: float = 0.0  # F-088's value of asking
    chosen: bool = False  # the student picked this intent from a clarifying question

    @property
    def top(self) -> tuple[str, float]:
        j = max(self.p, key=lambda k: self.p[k])
        return j, self.p[j]

    def log(self) -> dict[str, Any]:
        return {"decision": self.decision, "intent": self.intent, "p": {j: round(v, 3) for j, v in self.p.items()}, "asked": self.ask, "chosen": self.chosen}


def classify(message: str, page: dict[str, Any] | None = None, *, may_ask: bool = True) -> Guard:
    """F-074 and F-088 for one message. `may_ask` is False right after a clarifying question (one per flow)."""
    k = triggers(message)
    pj = page_intent(page)
    z = {j: W_TRIGGER * k[j] + W_PAGE * (1 if pj == j else 0) for j in INTENTS}
    p = softmax(z)
    ranked = sorted(INTENTS, key=lambda j: (-p[j], INTENTS.index(j)))
    first, second = p[ranked[0]], p[ranked[1]]
    if first >= DISPATCH_P and first - second >= DISPATCH_MARGIN:
        return Guard("dispatch", ranked[0], p)
    plausible = [j for j in ranked if z[j] > 0]
    change = wants_change(message)
    split = sum(k.values()) >= 2
    value = (1 - first) * (1.0 if change else 0.5)
    ask = may_ask and len(plausible) >= 2 and (change or split) and value >= QUESTION_VALUE
    return Guard("clarify", None, p, ask=ask, options=plausible[:MAX_OPTIONS] if ask else [], value=round(value, 3))


def chosen(intent: str) -> Guard:
    """The student tapped an option of a clarifying question: dispatch with that intent."""
    return Guard("dispatch", intent, {j: 1.0 if j == intent else 0.0 for j in INTENTS}, chosen=True)


def option_for(answer: str, options: list[str]) -> str | None:
    """Which offered intent a reply picks: the chip's own words, or the intent's name."""
    a = _norm(answer).strip(" .!")
    for j in options:
        if a in (_norm(OPTION_LABEL[j]), j):
            return j
    return None


def clarify_payload(g: Guard) -> dict[str, Any]:
    """The `clarify` chat event: one short question and its options."""
    return {"question": QUESTION, "options": [{"intent": j, "label": OPTION_LABEL[j]} for j in g.options]}


def hint(g: Guard, message: str) -> str | None:
    """The short system hint for this turn, or None. Learn and records rules apply whenever their trigger fired,
    even when the guard did not dispatch, because those two rules never depend on certainty."""
    parts: list[str] = []
    if g.decision == "dispatch" and g.intent:
        parts.append(HINT[g.intent])
        if g.chosen:
            parts.append("They picked this in answer to your clarifying question: now answer their earlier request with it in mind, without asking another question.")
    else:
        k = triggers(message)
        parts += [HINT[j] for j in ("learn", "records") if k[j]]
    return ("<intent_check>\n" + "\n".join(parts) + "\n</intent_check>") if parts else None
