import json
import shutil

from conftest import write_taxonomy
from kb.files import TAXONOMY, load_inputs, supports
from kb.select import acquisition, evidence_plan, propose_tiers, reading, selected, selected_for_goal, tiers, write_tiers


def by_id(inputs):
    return {v.variant_id: v for v in inputs.variants}


def test_how_a_source_is_obtained_and_read_follows_from_the_registry(inputs):
    s = inputs.sources
    assert (acquisition(s["onet"]), reading(s["onet"])) == ("api", "table")
    assert (acquisition(s["curric"]), reading(s["curric"])) == ("fetch", "text")
    assert (acquisition(s["guides"]), reading(s["guides"])) == ("search", "text")  # no single link
    assert (acquisition(s["panel"]), reading(s["panel"])) == ("collect", "person")  # does not exist yet


def test_tiers_in_the_registry_are_used_and_a_source_without_one_is_parked(tmp_path, registry):
    del registry["sources"][1]["tier"]
    tier_of, basis = tiers(load_inputs(write_taxonomy(tmp_path, registry=registry)))
    assert basis == "registry"
    assert (tier_of["onet"], tier_of["curric"], tier_of["cert"], tier_of["panel"]) == ("core", "parked", "specific", "parked")


def test_without_tiers_in_the_registry_the_coverage_rule_proposes_them(tmp_path, registry):
    for s in registry["sources"]:
        del s["tier"]
    inputs = load_inputs(write_taxonomy(tmp_path, registry=registry))
    tier_of, basis = tiers(inputs)
    assert basis == "proposed"
    assert tier_of["onet"] == "core"  # a table is always core
    assert tier_of["panel"] == "parked"  # does not exist yet
    assert tier_of["cert"] == "specific"  # open, serves one variant, not needed for coverage
    # every variant gets three source classes from the core, or all the registry has for it
    for v in inputs.variants:
        open_classes = {s.cls for s in inputs.sources.values() if s.access == "open" and supports(s, v, inputs)}
        core_classes = {s.cls for s in inputs.sources.values() if tier_of[s.source_id] == "core" and supports(s, v, inputs)}
        assert len(core_classes) >= min(3, len(open_classes)), v.variant_id


def test_the_real_registry_carries_the_tier_counts_the_plan_quotes():
    inputs = load_inputs()
    tier_of, basis = tiers(inputs)
    assert basis == "registry"
    counts = {tier: sum(1 for t in tier_of.values() if t == tier) for tier in ("core", "specific", "parked")}
    assert counts == {"core": 20, "specific": 27, "parked": 43}
    tables = [s.source_id for s in inputs.sources.values() if reading(s) == "table"]
    assert tables == ["onet", "esco", "naukri_jobs_dataset", "it_job_roles_dataset", "linkedin_jobs_skills_dataset"]
    assert all(tier_of[s] == "core" for s in tables)  # a table is always core


def test_a_specific_source_is_read_only_at_full_depth(inputs):
    tier_of, _ = tiers(inputs)
    v = by_id(inputs)
    assert "cert" in [s.source_id for s in selected(inputs, tier_of, v["dev_backend"])]  # depth full
    tier_of["curric"] = "specific"
    assert "curric" not in [s.source_id for s in selected(inputs, tier_of, v["dev_entry"])]  # depth core
    assert "panel" not in [s.source_id for s in selected(inputs, tier_of, v["dev_backend"])]  # parked
    assert [s.source_id for s in selected_for_goal(inputs, tier_of, "dev")] == ["onet", "guides", "postings", "report"]


def test_the_evidence_plan_names_what_is_missing_and_why(inputs):
    tier_of, _ = tiers(inputs)
    plan = evidence_plan(inputs, tier_of, by_id(inputs)["dev_entry"])
    assert plan["classes"]["occupational_framework"] == ["onet"]
    assert {"source_id": "onet", "class": "occupational_framework", "tier": "core", "acquisition": "api", "read": "table", "indirect": True} in plan["sources"]
    assert plan["missing_classes"] == [{"class": "expert_judgement", "left_out": [{"source_id": "panel", "why": "does not exist yet"}]}]


def test_writing_tiers_changes_nothing_else_in_the_registry(tmp_path):
    shutil.copy(TAXONOMY / "goals.json", tmp_path / "goals.json")
    path = shutil.copy(TAXONOMY / "source-registry.json", tmp_path / "source-registry.json")
    before = json.loads(path.read_text())
    tier_of = propose_tiers(load_inputs(tmp_path))
    write_tiers(path, tier_of)
    after = json.loads(path.read_text())
    assert [s["tier"] for s in after["sources"]] == [tier_of[s["source_id"]] for s in before["sources"]]
    for doc in (before, after):
        for s in doc["sources"]:
            s.pop("tier", None)
    assert after == before
    assert tiers(load_inputs(tmp_path)) == (tier_of, "registry")
    # a second write replaces the tier instead of adding another line
    tier_of["onet"] = "parked"
    write_tiers(path, tier_of)
    again = json.loads(path.read_text())
    assert again["sources"][0]["tier"] == "parked"
    assert sum(1 for s in again["sources"] if "tier" in s) == path.read_text().count('\t\t\t"tier": ') == len(before["sources"])


def test_tiers_are_added_to_a_registry_that_has_none(tmp_path, registry):
    for s in registry["sources"]:
        del s["tier"]
    folder = write_taxonomy(tmp_path, registry=registry)
    path = folder / "source-registry.json"
    path.write_text(json.dumps(registry, indent="\t"))
    tier_of = propose_tiers(load_inputs(folder))
    write_tiers(path, tier_of)
    assert tiers(load_inputs(folder)) == (tier_of, "registry")
