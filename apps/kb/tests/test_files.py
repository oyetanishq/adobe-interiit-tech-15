from conftest import write_taxonomy
from kb.files import load_inputs, problems, supports, supports_goal


def test_the_real_files_pass_every_check():
    inputs = load_inputs()
    assert problems(inputs) == []
    assert (len(inputs.goal_ids), len(inputs.variants), len(inputs.sources)) == (10, 83, 90)


def test_the_test_world_passes_every_check(inputs):
    assert problems(inputs) == []


def test_weights_must_sum_to_100_and_name_known_dimensions(tmp_path, goals):
    goals["kind_profiles"]["role"]["weights"]["expert_rating"] = 20
    goals["kind_profiles"]["research"]["weights"] = {"core_in_graduate_syllabi": 60, "made_up": 40}
    wrong = problems(load_inputs(write_taxonomy(tmp_path, goals)))
    assert "goals.json: the weights of kind role sum to 110, not 100" in wrong
    assert "goals.json: kind research has a weight for made_up, which the engine does not know how to compute" in wrong
    assert "goals.json: kind research has no weight for the dimension faculty_rating" in wrong


def test_every_kind_in_use_needs_a_profile_and_a_floor_must_name_a_dimension(tmp_path, goals):
    del goals["kind_profiles"]["competition"]
    goals["kind_profiles"]["role"]["floor"]["dimension"] = "nowhere"
    wrong = problems(load_inputs(write_taxonomy(tmp_path, goals)))
    assert "goals.json: kind competition (used by dev_contest) has no entry in kind_profiles" in wrong
    assert "goals.json: the floor of kind role names nowhere, which is not one of its dimensions" in wrong


def test_confidence_numbers_and_cut_offs_are_checked(tmp_path, goals):
    goals["confidence"]["weights"]["stability"] = 50
    goals["necessity_cutoffs"] = {"MUST": 50, "SHOULD": 75, "COULD": 30}
    del goals["confidence"]["caps"]["estimated_level"]
    wrong = problems(load_inputs(write_taxonomy(tmp_path, goals)))
    assert "goals.json: the confidence weights sum to 110, not 100" in wrong
    assert "goals.json: necessity_cutoffs must fall from MUST to SHOULD to COULD" in wrong
    assert "goals.json: confidence.caps has no estimated_level" in wrong


def test_the_registry_must_match_goals_json(tmp_path, registry):
    registry["sources"][0]["goals"] = ["nope"]
    registry["sources"][1]["variants"] = ["dev_nope"]
    registry["sources"][2]["tier"] = "sometimes"
    registry["sources"] = [s for s in registry["sources"] if s["source_id"] != "gsoc"]
    wrong = problems(load_inputs(write_taxonomy(tmp_path, registry=registry)))
    assert "source-registry.json: onet lists the goal nope, which is not in goals.json" in wrong
    assert "source-registry.json: curric lists the variant dev_nope, which is not in goals.json" in wrong
    assert "source-registry.json: guides has tier sometimes; it must be core, specific or parked" in wrong
    assert "the engine's dimension rules name the source gsoc, which is not in source-registry.json" in wrong


def test_a_source_supports_a_goal_or_only_the_variants_it_lists(inputs):
    by_id = {v.variant_id: v for v in inputs.variants}
    s = inputs.sources
    assert supports(s["curric"], by_id["dev_entry"], inputs) and not supports(s["curric"], by_id["civil_exam"], inputs)
    assert supports(s["cert"], by_id["dev_backend"], inputs) and not supports(s["cert"], by_id["dev_entry"], inputs)
    assert supports(s["panel"], by_id["civil_exam"], inputs)  # goals: all
    assert supports_goal(s["curric"], "dev", inputs) and not supports_goal(s["cert"], "dev", inputs)
