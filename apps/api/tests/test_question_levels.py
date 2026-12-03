"""Which questions a quiz asks (api/question_levels.py): the module's place in its topic sets the levels, nothing
above the band is asked, new questions come first, and the same inputs give the same questions. No database."""

import pytest

from api import bank, question_levels
from api.engine import kb
from api.question_levels import band, pick


@pytest.mark.parametrize(
    ("count", "bands"),
    [
        (1, [(1, 3)]),
        (2, [(1, 2), (2, 3)]),
        (3, [(1, 1), (2, 2), (3, 3)]),
        (6, [(1, 1), (1, 1), (2, 2), (2, 2), (3, 3), (3, 3)]),
    ],
)
def test_band_follows_position(count, bands):
    assert [band(i, count) for i in range(count)] == bands


def test_band_never_starts_high_and_always_ends_at_three():
    for count in range(1, 30):
        got = [band(i, count) for i in range(count)]
        assert got[0][0] == 1 and got[-1][1] == 3
        assert all(lo <= hi for lo, hi in got)
        assert all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(got, got[1:]))  # never goes back down


def _q(qid: str, level: int, module_id: str | None = None) -> bank.Question:
    return bank.Question(id=qid, topic_id="t", skill_id="s", software="mcq", title=qid, level=level, module_id=module_id)


POOL = [_q(f"l{lv}-{i}", lv) for lv in (1, 2, 3) for i in range(4)]


def test_nothing_above_the_band():
    got = pick(POOL, 10, levels=(1, 1), met=set(), wrong=set(), seed="x")
    assert {q.level for q in got} == {1}
    assert len(got) == 4  # only four level-1 questions exist: a short quiz, not a harder one


def test_one_module_topic_climbs():
    got = pick(POOL, 6, levels=(1, 3), met=set(), wrong=set(), seed="x")
    assert [q.level for q in got] == [1, 1, 2, 2, 3, 3]


def test_new_questions_first_then_lower_levels_then_practice():
    met = {"l2-0", "l2-1", "l2-2"}
    got = pick(POOL, 6, levels=(2, 2), met=met, wrong={"l2-1"}, seed="x")
    ids = [q.id for q in got]
    assert "l2-3" in ids  # the one new question in the band
    assert sum(1 for q in got if q.level == 1) == 4  # then new ones a level down
    assert "l2-1" in ids  # then practice, the one answered wrong first
    assert all(q.level <= 2 for q in got)


def test_own_module_first():
    pool = [*POOL, _q("mine", 1, "m1")]
    got = pick(pool, 1, levels=(1, 1), met=set(), wrong=set(), seed="x", module_id="m1")
    assert got[0].id == "mine"


def test_seeded():
    a = pick(POOL, 5, levels=(1, 3), met=set(), wrong=set(), seed="u1")
    assert a == pick(POOL, 5, levels=(1, 3), met=set(), wrong=set(), seed="u1")
    others = {tuple(q.id for q in pick(POOL, 5, levels=(1, 3), met=set(), wrong=set(), seed=f"u{i}")) for i in range(10)}
    assert len(others) > 1


def test_module_and_topic_bands_on_the_seed():
    topic, chain = next((t, c) for t, c in kb().chain.items() if len(c) >= 3)
    ids = [m.module_id for m in chain]
    assert question_levels.module_band(ids[0])[0] == 1
    assert question_levels.module_band(ids[-1])[1] == 3
    assert question_levels.module_band("not-a-module") is None
    # a topic quiz follows the first module not finished; all finished, any level
    assert question_levels.topic_band(topic, set()) == question_levels.module_band(ids[0])
    assert question_levels.topic_band(topic, set(ids[:-1])) == question_levels.module_band(ids[-1])
    assert question_levels.topic_band(topic, set(ids)) == question_levels.FULL
