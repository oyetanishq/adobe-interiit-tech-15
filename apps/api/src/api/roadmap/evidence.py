"""Topic mastery from counted answers: one estimate per topic and the six states.

Pure: answers in, a `TopicState` out. The caller decides which answers count (a first attempt, not rushed,
not helped); this module only does the maths. The rules and the reason for every number are in
docs/personalisation/README.md ("Decisions" and "The design").

The estimate is Bayesian knowledge tracing (BKT): the probability that the student knows the topic, moved by
each answer. A topic is mastered when the estimate reaches the bar, the last three counted answers are correct
and three or more questions were answered. After that it is re-checked 7, 14 and 28 days later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

# starting estimate: nothing known, and after a strong course grade
P0, P0_STRONG_GRADE = 0.20, 0.45
SLIP, LEARN = 0.10, 0.10
# chance of a right answer without knowing: one in four on a 4-option question, close to none on a task
GUESS = {"mcq": 0.25, "practical": 0.05, "written": 0.05}
MASTERY = 0.95
GATEWAY_MASTERY = 0.98  # topics three or more others depend on, and level 3 where no hands-on task exists
GATEWAY_DEPENDENTS = 3
LOW = 0.40  # under this after three answers the topic is weak: its prerequisite is reviewed first
MIN_ANSWERS = 3
STUCK_AFTER = 10  # counted answers without mastery before the method has to change
RECHECK_DAYS = (7, 14, 28)


# a written answer is "right" from half its marks, a hands-on task from 70% (api/answers.py WRITTEN_PASS, PRACTICAL_PASS);
# the caller says which with `correct`
GUESS_UNSURE = 0.5  # a right answer the student marked "Guessing" counts weakly: as if half could guess it
CONFIDENCE = ("guessing", "fairly sure", "certain")  # 0, 1, 2 in attempts.confidence


def bkt(p: float, correct: bool, guess: float = GUESS["mcq"]) -> float:
    """One update of the estimate after one answer."""
    if correct:
        q = p * (1 - SLIP) / (p * (1 - SLIP) + (1 - p) * guess)
    else:
        q = p * SLIP / (p * SLIP + (1 - p) * (1 - guess))
    return q + (1 - q) * LEARN


def guess_slip(kind: str, level: int | None = None, action: str | None = None) -> tuple[float, float]:
    """The chance of a right answer without knowing (guess) and of a wrong one despite knowing (slip), per item
    (docs/assessment/mastery-checks.md, 2.4). An MCQ we know nothing about keeps the old 0.25 / 0.10."""
    if kind == "practical":
        return 0.03, SLIP  # hidden tests almost never pass by luck
    if kind == "written":
        return 0.05, SLIP  # 150-300 words that tick the checks can't be guessed
    if kind == "why":
        return 0.08, SLIP  # an MCQ with a right reason
    if level == 3 or action in ("evaluate", "create"):
        return 0.20, 0.12  # options closer together; slips more common
    if level == 1 or action == "remember":
        return 0.30, 0.08  # recognising is easy to fake
    return GUESS["mcq"], SLIP


def bkt_soft(p: float, s: float, guess: float, slip: float = SLIP) -> float:
    """One update with partial credit: the score s (0..1) itself, not right/wrong. s = 1 and s = 0 give exactly
    bkt()'s right and wrong updates."""
    s = min(1.0, max(0.0, s))
    yes = s * (1 - slip) + (1 - s) * slip  # how likely this score is if they know the topic
    no = s * guess + (1 - s) * (1 - guess)  # and if they don't
    q = p * yes / (p * yes + (1 - p) * no)
    return q + (1 - q) * LEARN


@dataclass
class TopicState:
    topic_id: str
    prior: float = P0
    threshold: float = MASTERY
    p: float | None = None  # None until the first counted answer
    answers: int = 0
    correct: int = 0
    last: list[bool] = field(default_factory=list)  # the last three counted answers
    status: str = "unknown"  # unknown | provisional | learning | mastered | stuck
    basis: str | None = None  # why it is provisional: check | grade | inferred | related
    run: int = 0  # counted answers since the topic was last mastered or the method last changed
    methods: int = 0  # new methods tried while stuck (a worked example, a review)
    mastered_at: datetime | None = None
    checked_at: datetime | None = None  # the last successful check: mastery itself, then each passed re-check
    interval: int = RECHECK_DAYS[0]
    rechecks: list[tuple[datetime, bool]] = field(default_factory=list)  # answers given when a re-check was due
    hands_on: bool = False  # a hands-on task passed at its first full submit
    deep: bool = False  # mastered at the gateway bar: stands in for a hands-on pass where the bank has no task
    check_run: list[bool] = field(default_factory=list)  # the skill check's answers on this topic, in order
    low_at: datetime | None = None  # the wrong answer that left the estimate under LOW (the topic is weak)
    missed_at: datetime | None = None  # a re-check answered wrong, until the topic is mastered again
    lost: str | None = None  # why mastery was lost last time: recheck | low
    last_at: datetime | None = None
    # the "produce" rule: a topic the bank has written or hands-on items for is mastered only once one of them
    # passed: a written answer at half its marks, a task at 70% (docs/assessment/mastery-checks.md, 2.4). False keeps the old rule.
    needs_produce: bool = False
    produced: bool = False
    shown: set[str] = field(default_factory=set)  # recognise | explain | do: kinds of answer that passed
    unverified: bool = False  # the only "do" so far is a level-3 task passed at once, with no run first
    misconceptions: list[tuple[datetime, str]] = field(default_factory=list)  # wrong while "certain": (when, question)
    certain: list[bool] = field(default_factory=list)  # every answer marked "certain": was it right?

    @property
    def misconception(self) -> bool:
        """A wrong answer given as "certain" that no later explained or hands-on answer has cleared."""
        return bool(self.misconceptions)

    @property
    def estimate(self) -> float:
        return self.prior if self.p is None else self.p

    @property
    def check_passed(self) -> bool:
        """Three correct out of three in the skill check."""
        return len(self.check_run) >= MIN_ANSWERS and all(self.check_run[:MIN_ANSWERS])

    @property
    def clean(self) -> bool:
        """No counted answer has been wrong so far."""
        return self.correct == self.answers

    @property
    def due(self) -> datetime | None:
        """When the next re-check falls due. None while the topic is not mastered."""
        if self.status != "mastered" or self.checked_at is None:
            return None
        return self.checked_at + timedelta(days=self.interval)

    def needs_refresh(self, today) -> bool:
        return self.due is not None and self.due.date() <= today

    def retention(self) -> tuple[int, int]:
        """(correct, asked) over the re-checks answered seven or more days after mastery."""
        return sum(1 for _, ok in self.rechecks if ok), len(self.rechecks)


def add_answer(
    ts: TopicState,
    at: datetime,
    correct: bool,
    kind: str = "mcq",
    source: str = "",
    score: float | None = None,
    level: int | None = None,
    action: str | None = None,
    confidence: int | None = None,
    question_id: str = "",
    unverified: bool = False,
) -> None:
    """Move one topic by one counted answer. `score` is the partial credit (0..1) of a written or hands-on
    answer; `correct` is whether it reached the pass mark. `confidence`: 0 guessing, 1 fairly sure, 2 certain."""
    due = ts.due
    s = float(correct) if score is None or kind == "mcq" else score
    guess, slip = guess_slip(kind, level, action)
    if kind == "mcq" and correct and confidence == 0:
        guess = max(guess, GUESS_UNSURE)
    ts.p = bkt_soft(ts.estimate, s, guess, slip)
    ts.answers += 1
    ts.correct += int(correct)
    ts.last = (ts.last + [correct])[-MIN_ANSWERS:]
    ts.last_at = at
    if kind == "practical" and correct:
        ts.hands_on = True
        ts.unverified = unverified and not ("do" in ts.shown and not ts.unverified)
    if correct:
        ts.shown.add({"mcq": "recognise", "written": "explain", "practical": "do"}.get(kind, "recognise"))
    if kind in ("written", "practical") and correct:
        ts.produced = True
        ts.misconceptions.clear()  # explaining or doing it right clears an old false belief
        if kind == "written":
            ts.unverified = False  # the explain item that follows an unverified pass
    if confidence == 2 and kind == "mcq":
        ts.certain.append(correct)
        if not correct:
            ts.misconceptions = (ts.misconceptions + [(at, question_id)])[-5:]
    if source == "diagnostic":
        ts.check_run.append(correct)

    if ts.status == "mastered":
        if due is not None and at >= due:  # this answer is the re-check
            ts.rechecks.append((at, correct))
            if correct:
                ts.checked_at = at
                later = [d for d in RECHECK_DAYS if d > ts.interval]
                ts.interval = later[0] if later else RECHECK_DAYS[-1]
                ts.deep = ts.deep or ts.p >= GATEWAY_MASTERY
            else:
                _lose(ts, at, "recheck")
                ts.interval = max(RECHECK_DAYS[0], ts.interval // 2)
        elif ts.p < LOW:  # several wrong answers in a row overturn it before the re-check
            _lose(ts, at, "low")
        elif ts.p >= GATEWAY_MASTERY:
            ts.deep = True
        return

    ts.run += 1
    if ts.answers >= MIN_ANSWERS and len(ts.last) == MIN_ANSWERS and all(ts.last) and ts.p >= ts.threshold and (ts.produced or not ts.needs_produce):
        ts.status = "mastered"
        ts.mastered_at = ts.checked_at = at
        ts.deep = ts.p >= GATEWAY_MASTERY
        ts.run = 0
        ts.low_at = ts.missed_at = None
    else:
        ts.status = "stuck" if ts.run >= STUCK_AFTER else "learning"
        if ts.answers >= MIN_ANSWERS and ts.p < LOW:
            if not correct:
                ts.low_at = at
        else:
            ts.low_at = None


def _lose(ts: TopicState, at: datetime, why: str) -> None:
    ts.status = "learning"
    ts.lost = why
    ts.run = 0
    ts.deep = False
    if why == "recheck":
        ts.missed_at = at
    else:
        ts.low_at = at


def new_method(ts: TopicState, at: datetime) -> None:
    """The student tried another way in (a worked example, a review) while stuck: back to learning."""
    if ts.status == "stuck":
        ts.status = "learning"
        ts.run = 0
        ts.methods += 1


def level(ts: TopicState, has_hands_on: bool) -> int:
    """The level the roadmap accepts as shown: 2 when mastered, 3 with a hands-on pass as well
    (or the gateway bar, for a topic the bank has no hands-on task for)."""
    if ts.status != "mastered":
        return 0
    return 3 if ts.hands_on or (ts.deep and not has_hands_on) else 2


def shown(p: float) -> str:
    """An estimate as the student sees it. It never reads 1.00: the model is never certain."""
    return f"{min(p, 0.99):.2f}"


def reason(ts: TopicState) -> str:
    """One line a student can read: why the topic is in this state."""
    n, c = ts.answers, ts.correct
    counted = f"{c} of {n} counted answer{'s' if n != 1 else ''} correct"
    if ts.status == "mastered":
        when = ts.mastered_at.strftime("%-d %b") if ts.mastered_at else ""
        passed = sum(1 for _, ok in ts.rechecks if ok)
        extra = f"; {passed} re-check{'s' if passed != 1 else ''} passed" if passed else ""
        return f"Mastered on {when}: the last three answers were correct, estimate {shown(ts.estimate)}{extra}"
    if ts.status == "provisional":
        if ts.basis == "check":
            return "Passed the skill check (3 of 3). The next module's check confirms it"
        why = {
            "grade": "A strong course grade",
            "related": "A closely related topic is mastered, so this one starts ahead",
        }.get(ts.basis or "", "A later topic passed the skill check, so this one is assumed for now")
        if n:  # tested a little, every answer right so far
            return f"{why}, and {counted} here so far (estimate {shown(ts.estimate)}). Mastery needs three correct answers in a row and an estimate of {ts.threshold:.2f}"
        return f"{why}. Not tested here yet, so it only sets the starting point" if ts.basis == "grade" else f"{why}. Not tested itself yet"
    if ts.status == "stuck":
        return f"{ts.run} answers without reaching mastery ({counted}). Time to try another way in"
    if ts.status == "learning":
        if ts.missed_at is not None:
            return f"Missed its re-check on {ts.missed_at.strftime('%-d %b')}. Three correct answers in a row bring it back"
        if ts.low_at is not None:
            return f"{counted}, estimate {shown(ts.estimate)}: its prerequisite is reviewed first"
        if ts.needs_produce and not ts.produced and ts.answers >= MIN_ANSWERS and len(ts.last) == MIN_ANSWERS and all(ts.last) and ts.estimate >= ts.threshold:
            return f"{counted}, estimate {shown(ts.estimate)}. Mastery needs a written answer at half its marks or a hands-on task at 70%: recognising it is not yet explaining it"
        need = "three correct answers in a row" if not (len(ts.last) == MIN_ANSWERS and all(ts.last)) else "one more correct answer"
        need += "" if ts.produced or not ts.needs_produce else ", then a written answer at half its marks or a hands-on task at 70%"
        return f"{counted}, estimate {shown(ts.estimate)}. Mastery needs {need} and an estimate of {ts.threshold:.2f}"
    return "No evidence yet"
