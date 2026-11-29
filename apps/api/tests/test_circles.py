"""Study Circles matching (api/circles.py): Discover's reasons and order, and Skill Exchange pairs. No database."""

from api.circles import match, pairs

LABELS = {"topic:a": "Hashing", "topic:b": "Graphs", "course:x": "Thermodynamics", "topic:c": "Trees"}


def person(pid, name, offer=(), need=(), semester=5):
    return {"id": pid, "name": name, "offer": set(offer), "need": set(need), "semester": semester}


def test_help_for_your_needs_counts_most():
    me = {"offer": {"course:x"}, "need": {"topic:a", "topic:b"}, "semester": 5}
    helps_me = [person(1, "Riya Sen", offer={"topic:a", "topic:b"}, semester=3)]
    i_help = [person(2, "Arjun Kumar", need={"course:x"}, semester=3)]
    a, b = match(me, helps_me, LABELS), match(me, i_help, LABELS)
    assert a["score"] > b["score"]
    assert a["reasons"][0] == {"kind": "helps_you", "text": "Riya can help you with Hashing"}
    assert b["reasons"] == [{"kind": "you_help", "text": "You can help Arjun with Thermodynamics"}]


def test_semester_and_no_overlap():
    me = {"offer": set(), "need": set(), "semester": 5}
    fit = match(me, [person(1, "Riya Sen"), person(2, "Ira Rao")], LABELS)
    assert fit["score"] == 1
    assert fit["reasons"] == [{"kind": "semester", "text": "2 in your semester"}]
    assert match({**me, "semester": None}, [person(1, "Riya Sen")], LABELS)["score"] == 0


def test_an_item_is_counted_once_however_many_can_help():
    me = {"offer": set(), "need": {"topic:a"}, "semester": None}
    fit = match(me, [person(1, "A B", offer={"topic:a"}), person(2, "C D", offer={"topic:a"})], LABELS)
    assert fit["helps_you"] == 1 and len(fit["reasons"]) == 1


def test_pairs_put_the_most_useful_partner_first():
    members = [
        person(1, "Me", offer={"topic:c"}, need={"topic:a", "topic:b"}),
        person(2, "Little Help", need={"topic:c"}),
        person(3, "Big Help", offer={"topic:a", "topic:b"}),
    ]
    out = pairs(1, members, LABELS)
    assert [p["user_id"] for p in out] == [3, 2]
    assert [i["label"] for i in out[0]["they_help"]] == ["Graphs", "Hashing"]
    assert out[1]["you_help"] == [{"key": "topic:c", "label": "Trees"}]
    assert pairs(99, members, LABELS) == []
