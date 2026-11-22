from conftest import SCALES, ev
from kb.proficiency import class_levels, load_crosswalks, mapped_level, required_level, weighted_median
from kb.files import TAXONOMY


def test_a_level_is_mapped_through_the_table_of_its_scale():
    assert mapped_level(ev("a", "curric", "x", level=3, level_scale="kb"), SCALES) == 3
    assert mapped_level(ev("a", "curric", "x", level=7, level_scale="kb"), SCALES) is None  # not one of the five levels
    assert mapped_level(ev("a", "curric", "x", level="Analyse", level_scale="bloom"), SCALES) == 3
    assert [mapped_level(ev("a", "curric", "x", level=v, level_scale="seven"), SCALES) for v in (0, 3.9, 4, 7)] == [1, 2, 3, 5]
    assert mapped_level(ev("a", "curric", "x", level=3, level_scale="unknown"), SCALES) is None
    assert mapped_level(ev("a", "curric", "x"), SCALES) is None


def test_the_shipped_crosswalks_load():
    scales = load_crosswalks(TAXONOMY)
    assert mapped_level(ev("a", "curric", "x", level=4, level_scale="kb"), scales) == 4
    assert mapped_level(ev("a", "curric", "x", level="apply", level_scale="bloom"), scales) == 2


def test_each_class_gives_one_level_weighted_by_its_authority(inputs):
    records = [
        ev("g1", "guides", "x", level=3, level_scale="kb"),  # selection standard: strong for a role
        ev("c1", "curric", "x", level=2, level_scale="kb"),  # curriculum standard: supporting
        ev("c2", "curric", "x", level=2, level_scale="kb"),
        ev("p1", "postings", "x", level=4, level_scale="kb"),  # posting wording sets no level
    ]
    direct = {r.evidence_id: "direct" for r in records}
    levels = class_levels("role", records, direct, inputs.sources, SCALES)
    assert levels == {"selection_standard": (3, 2.0), "curriculum_standard": (2, 1.0)}
    assert required_level("role", "MUST", levels) == (3, "evidence")
    # evidence that is not direct counts half
    direct["g1"] = "generic"
    assert class_levels("role", records, direct, inputs.sources, SCALES)["selection_standard"] == (3, 1.0)


def test_the_weighted_median_takes_the_higher_level_on_an_even_split():
    assert weighted_median({"a": (2, 1.0), "b": (3, 1.0)}) == 3
    assert weighted_median({"a": (2, 3.0), "b": (4, 1.0)}) == 2
    assert weighted_median({"a": (1, 1.0), "b": (3, 1.0), "c": (4, 1.0)}) == 3


def test_without_a_signal_the_level_is_estimated_from_the_label():
    assert required_level("role", "MUST", {}) == (3, "estimated")
    assert required_level("role", "SHOULD", {}) == (2, "estimated")
    assert required_level("role", "COULD", {}) == (2, "estimated")


def test_level_5_is_kept_only_for_research_and_competition():
    assert required_level("role", "MUST", {"a": (5, 1.0)}) == (4, "evidence")
    assert required_level("research", "MUST", {"a": (5, 1.0)}) == (5, "evidence")
