from recmodel2 import bank
from recmodel2.quiz import answer_event, feedback, finish_event, pick_items, question
from recmodel2.quizplan import Work
from recmodel2.solve import assign_weeks

SOLVER = {"deterministic_time": 0.5, "wall_seconds": 60.0}


def test_checks_catch_the_usual_mistakes(graph):
    good = graph.items["dsa.hashing.L2.q01"]
    passages = graph.passages
    levels = {"dsa.hashing": {2, 3}, "programming.collections_strings": {2}}
    assert bank.check_items([good], passages, levels) == []

    def problems(**change):
        return " | ".join(bank.check_items([bank.Item(**{**good.__dict__, **change})], passages, levels))

    assert "not in passage" in problems(quote="these words are not in the passage at all, truly")
    assert "words" in problems(quote="a hash function")
    assert "options" in problems(options=("a", "b", "c"))
    assert "repeat" in problems(options=("a", "a", "b", "c"))
    assert "not allowed" in problems(options=("an index", "a list", "a stack", "All of the above"))
    assert "out of range" in problems(answer=4)
    assert "no module at level" in problems(item_id="dsa.hashing.L1.q01", level=1)
    assert "unknown passage" in problems(passage_id="Nowhere#p9")
    assert "used twice" in " | ".join(bank.check_items([good, good], passages, levels))


def test_paragraphs_skip_headings_and_short_lines():
    text = "== History ==\nShort.\n" + "A real paragraph that is long enough to be kept as a passage.\n\n=== Sub ===\n" + "Another paragraph that is also long enough to be kept here."
    assert len(bank.paragraphs(text)) == 2
    assert bank.squash("a  b\n c") == "a b c"


def test_questions_are_chosen_the_same_way_every_time_and_unseen_ones_first(graph, profile):
    first = pick_items(graph, profile, [], "topic:dsa.hashing:L2", 5)
    assert first == pick_items(graph, profile, [], "topic:dsa.hashing:L2", 5)
    assert len(set(first)) == 5
    other = dict(profile, student_id="S002")
    assert pick_items(graph, other, [], "topic:dsa.hashing:L2", 5) != first

    log = [answer_event(graph, "topic:dsa.hashing:L2", item_id, 0, f"2025-08-10T18:0{n}:00") for n, item_id in enumerate(first)]
    log.append(finish_event("topic:dsa.hashing:L2", "2025-08-10T18:30:00"))
    again = pick_items(graph, profile, log, "practice:dsa.hashing:L2:1", 3)
    assert not set(again) & set(first)  # three of the eight are still unseen
    assert pick_items(graph, profile, log, "check:dsa.hashing.hash_maps_sets", 3)
    assert set(pick_items(graph, profile, log, "mixed:dsa", 4)) <= set(graph.items)


def test_feedback_shows_the_answer_and_its_source(graph):
    item_id = "dsa.hashing.L2.q03"
    shown = question(graph, item_id)
    assert "answer" not in shown and len(shown["options"]) == 4
    wrong = feedback(graph, item_id, 2)
    assert wrong["correct"] is False and wrong["answer"] == 0
    assert wrong["quote"] in graph.passages["Hash_table#p0"].text
    assert wrong["source"]["licence"] == "CC BY-SA 4.0" and wrong["source"]["url"].startswith("https://")
    assert answer_event(graph, "topic:dsa.hashing:L2", item_id, 0, "2025-08-10T18:00:00")["correct"] is True


def test_week_solver_keeps_order_gaps_and_capacity():
    # four entries of 100 minutes, weeks of 150 minutes: b needs a, the quiz follows b within a week
    entries = [{"minutes": 100, "kind": "goal"} for _ in range(3)] + [{"minutes": 10, "kind": "quiz", "quiz_id": "topic:t:L1"}]
    work = Work(entries, before=[(0, 1), (1, 3)], sources={3: [1]}, modules={0: ["a"], 1: ["b"], 2: ["c"]}, pinned=[0])
    result = assign_weeks(work, [150, 150, 150], 2, None, SOLVER, 1)
    assert result["proven"]
    weeks = result["weeks"]
    assert weeks[0] == 0 and weeks[0] <= weeks[1] <= weeks[3] <= weeks[1] + 1
    assert weeks == sorted(weeks)  # a first build keeps the study order

    # on a replan, entries stay in the week they were in when they can
    stay = assign_weeks(work, [150, 150, 150], 2, {0: 0, 1: 1, 2: 2, 3: 1}, SOLVER, 1)
    assert stay["proven"] and stay["stages"][0] == {"objective": "least movement", "status": "OPTIMAL", "value": 0}
    assert stay["weeks"] == [0, 1, 2, 1]
    # both encodings give the same answer
    other = assign_weeks(work, [150, 150, 150], 2, {0: 0, 1: 1, 2: 2, 3: 1}, dict(SOLVER, encodings=["assign"]), 1)
    assert other["proven"] and other["weeks"] == stay["weeks"] and other["encoding"] == "assign"


def test_week_solver_with_nothing_to_place():
    assert assign_weeks(Work([]), [100], 0, None, SOLVER, 1)["weeks"] == []
