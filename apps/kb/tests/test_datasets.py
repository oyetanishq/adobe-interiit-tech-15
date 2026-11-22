import csv
import json
import zipfile

import kb.datasets as datasets
from conftest import write_taxonomy
from kb.cli import main
from kb.datasets import count_dataset, fetch, has_any, in_pool, in_variant, read_it_roles_csv, read_linkedin_skills_zip, read_naukri_jsonl, rules_problems, words, write_evidence
from kb.evidence import load_evidence
from kb.normalise import Matcher

SKILLS = {"programming": "Programming", "web_backend": "Web backend", "web_frontend": "Web frontend", "dsa": "Data structures and algorithms"}
ALIASES = {("dev", "java"): ("programming",), ("dev", "python"): ("programming",), ("dev", "spring"): ("web_backend",), ("dev", "react"): ("web_frontend",),
           ("dev", "team player"): ("ignore",)}


def naukri_file(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"jobId": str(i), "title": title, "tagsAndSkills": tags, "experience": exp}) + "\n" for i, (title, tags, exp) in enumerate(rows)))
    return path


POSTINGS = [
    ("Java Developer", "Java,Spring,Team player", "0-2 Yrs"),
    ("Java Developer", "java,spring,kafka", "1-3 Yrs"),
    ("Java Backend Developer", "Java,Python", "2-4 Yrs"),
    ("React JS Developer", "React,Java", "0-1 Yrs"),
    ("Senior Java Developer", "Java", "8-10 Yrs"),  # asks for too many years
    ("Sales Engineer", "Java", "0-1 Yrs"),  # excluded by its title
    ("Business Counselor", "Java", "0-1 Yrs"),  # not a developer title
]
CONFIG = {
    "goal": "dev", "file": "postings.jsonl", "url": "https://example.org/postings.jsonl", "format": "naukri_jsonl", "max_experience": 2,
    "include": ["developer", "engineer"], "exclude": ["sales"],
    "variants": {"dev_entry": {"all": True, "max_experience": 1}, "dev_backend": {"title": ["java developer", "backend"]}},
}


def test_titles_are_matched_by_whole_words_whatever_the_punctuation():
    assert words("Sr. .NET Developer (C#/C++)") == "sr net developer c# c++"
    assert has_any(words("React.js Developer"), ["react js"]) and not has_any(words("React Native Developer"), ["react js", "react developer"])
    assert has_any(words("ASP.NET developer"), ["asp net"]) and not has_any(words("Javascript Developer"), ["java"])


def test_the_naukri_reader_drops_repeats_and_reads_the_lowest_experience(tmp_path):
    path = naukri_file(tmp_path / "p.jsonl", POSTINGS[:2])
    path.write_text(path.read_text() + path.read_text() + "not json\n")
    found = list(read_naukri_jsonl(path))
    assert [(p.title, sorted(p.tags), p.experience) for p in found] == [("java developer", ["java", "spring", "team player"], 0), ("java developer", ["java", "kafka", "spring"], 1)]


def test_the_linkedin_reader_takes_title_and_country_from_the_link(tmp_path):
    rows = [
        ["job_link", "job_skills"],
        ["https://www.linkedin.com/jobs/view/process-engineer-at-acme-chemicals-123", "HAZOP, Process Control"],
        ["https://in.linkedin.com/jobs/view/senior-process-safety-engineer-at-acme-9", "PSM"],
        ["https://www.linkedin.com/jobs/view/process-engineer-at-acme-chemicals-123", "HAZOP"],  # the same link again
        ["not a link", "x"],
    ]
    text = "\n".join(",".join(f'"{c}"' for c in row) for row in rows)
    with zipfile.ZipFile(tmp_path / "skills.zip", "w") as z:
        z.writestr("job_skills.csv", text)
    found = list(read_linkedin_skills_zip(tmp_path / "skills.zip"))
    assert [(p.title, sorted(p.tags), p.country) for p in found] == [("process engineer", ["hazop", "process control"], "us"), ("senior process safety engineer", ["psm"], "in")]


def test_the_roles_reader_reads_one_role_per_row(tmp_path):
    with (tmp_path / "roles.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["Job Title", "Job Description", "Skills", "Certifications"], ["Backend Developer", "Builds APIs", "Java, Spring", "x"], ["Empty", "", "", ""]])
    assert [(p.title, sorted(p.tags)) for p in read_it_roles_csv(tmp_path / "roles.csv")] == [("backend developer", ["java", "spring"])]


def test_postings_are_chosen_by_title_and_experience_and_may_count_for_several_variants(tmp_path):
    found = list(read_naukri_jsonl(naukri_file(tmp_path / "p.jsonl", POSTINGS)))
    assert [in_pool(p, CONFIG) for p in found] == [True, True, True, True, False, False, False]
    assert [in_variant(p, CONFIG["variants"]["dev_entry"]) for p in found[:4]] == [True, True, False, True]
    assert [in_variant(p, CONFIG["variants"]["dev_backend"]) for p in found[:4]] == [True, True, True, False]
    assert not in_pool(found[0], {**CONFIG, "senior": ["java"]})


def test_skills_are_counted_per_variant_and_written_as_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(datasets, "MIN_COUNT", 1)
    path = naukri_file(tmp_path / "p.jsonl", POSTINGS)
    records, report = count_dataset("postings", CONFIG, path, Matcher(SKILLS, ALIASES), min_postings=3)
    assert {e.evidence_id: (e.count, e.total) for e in records} == {
        "postings:dev_entry:programming": (3, 3),
        "postings:dev_entry:web_backend": (2, 3),
        "postings:dev_entry:web_frontend": (1, 3),
        "postings:dev_backend:programming": (3, 3),  # java and python in one posting count once
        "postings:dev_backend:web_backend": (2, 3),
    }
    first = next(e for e in records if e.evidence_id == "postings:dev_backend:programming")
    assert (first.goal_id, first.variants, first.stance, first.verified, first.document_id) == ("dev", ("dev_backend",), "mentions", True, "p.jsonl")
    assert first.locator == "tags: java (3), python (1)"
    assert (report["postings_read"], report["postings_in_pool"]) == (7, 4)
    assert report["variants"]["dev_backend"] == {"postings": 3, "used": True, "skills": 2}
    assert report["tag_mentions"] == {"mapped": {"count": 8, "share": 80.0}, "ignored": {"count": 1, "share": 10.0}, "unmatched": {"count": 1, "share": 10.0}}
    assert report["top_unmatched"] == {"kafka": 1}


def test_a_variant_with_too_few_postings_and_a_rarely_counted_skill_give_no_evidence(tmp_path):
    path = naukri_file(tmp_path / "p.jsonl", POSTINGS)
    records, report = count_dataset("postings", CONFIG, path, Matcher(SKILLS, ALIASES), min_postings=4)
    assert records == [] and report["variants"]["dev_entry"] == {"postings": 3, "used": False, "skills": 0}
    records, _ = count_dataset("postings", CONFIG, path, Matcher(SKILLS, ALIASES), min_postings=3)
    assert sorted(e.skill_id for e in records) == ["programming", "programming"]  # the others are in fewer than 3 postings


def test_a_list_of_roles_gives_records_without_counts(tmp_path):
    with (tmp_path / "roles.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["Job Title", "Job Description", "Skills", "Certifications"], ["Backend Developer", "", "Java, Spring", ""], ["Java Developer", "", "Java", ""]])
    config = {"goal": "dev", "format": "it_roles_csv", "counted": False, "variants": {"dev_backend": {"title": ["backend developer", "java developer"]}}}
    records, _ = count_dataset("report", config, tmp_path / "roles.csv", Matcher(SKILLS, ALIASES), min_postings=100)
    assert [(e.skill_id, e.count, e.total, e.variants) for e in records] == [("programming", None, None, ("dev_backend",)), ("web_backend", None, None, ("dev_backend",))]


def test_written_evidence_loads_back_unchanged(tmp_path, inputs, monkeypatch):
    monkeypatch.setattr(datasets, "MIN_COUNT", 1)
    records, _ = count_dataset("postings", CONFIG, naukri_file(tmp_path / "p.jsonl", POSTINGS), Matcher(SKILLS, ALIASES), min_postings=3)
    write_evidence(tmp_path / "evidence" / "postings.jsonl", records)
    loaded, wrong = load_evidence(tmp_path / "evidence" / "postings.jsonl", inputs)
    assert wrong == [] and loaded == sorted(records, key=lambda e: e.evidence_id)
    assert "senior" not in (tmp_path / "evidence" / "postings.jsonl").read_text()  # fields at their default are left out


def test_fetch_records_a_file_that_is_already_there_without_downloading(tmp_path):
    rules = {"datasets": {"postings": CONFIG}}
    path = naukri_file(tmp_path / "raw" / "postings" / "postings.jsonl", POSTINGS[:1])
    manifest = fetch(rules, tmp_path / "raw", tmp_path / "manifest.json")
    assert [(m["source_id"], m["file"], m["url"], m["bytes"]) for m in manifest] == [("postings", "postings/postings.jsonl", "https://example.org/postings.jsonl", path.stat().st_size)]
    assert len(manifest[0]["sha256"]) == 64 and json.loads((tmp_path / "manifest.json").read_text()) == manifest
    (tmp_path / "manifest.json").write_text(json.dumps([{**manifest[0], "fetched_at": "2020-01-01"}]))
    assert fetch(rules, tmp_path / "raw", tmp_path / "manifest.json")[0]["fetched_at"] == "2020-01-01"  # the first date is kept


def test_the_rules_file_is_checked_against_goals_and_registry(inputs):
    rules = {"datasets": {"postings": CONFIG, "nowhere": {**CONFIG, "format": "xml", "goal": "mars", "variants": {"civil_exam": {}}}}}
    assert rules_problems(rules, inputs) == [
        "dataset-rules.json: nowhere is not a source in the registry",
        "dataset-rules.json: nowhere has the format xml, which no reader parses",
        "dataset-rules.json: nowhere names the goal mars, which is not in goals.json",
        "dataset-rules.json: nowhere lists civil_exam, which is not a variant of mars",
    ]


def test_from_dataset_file_to_profiles_on_the_command_line(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(datasets, "MIN_COUNT", 1)
    folder, data = write_taxonomy(tmp_path / "taxonomy"), tmp_path / "data"
    (folder / "dataset-rules.json").write_text(json.dumps({"min_postings": 3, "datasets": {"postings": CONFIG}}))
    (folder / "aliases.csv").write_text("goal_id,phrase,skill_id\n" + "".join(f"{g},{p},{';'.join(s)}\n" for (g, p), s in ALIASES.items()))
    (tmp_path / "skills.csv").write_text("skill_id,name\n" + "".join(f"{k},{v}\n" for k, v in SKILLS.items()))
    naukri_file(data / "raw" / "postings" / "postings.jsonl", POSTINGS)
    base = ["--taxonomy", str(folder), "--data", str(data), "--skills", str(tmp_path / "skills.csv")]
    assert main(base + ["check"]) == 0 and "datasets 1, documents 0, skills 4, aliases 5" in capsys.readouterr().out
    assert main(base + ["fetch"]) == 0
    assert main(base + ["datasets"]) == 0
    out = capsys.readouterr().out
    assert "postings: 4 of 7 postings used, 5 evidence records" in out and "tag mentions: mapped 80.0%, ignored 10.0%, unmatched 10.0%" in out
    assert json.loads((data / "reports" / "datasets.json").read_text())[0]["top_unmatched"] == {"kafka": 1}
    assert main(base + ["run", "--date", "2026-01-01"]) == 0
    doc = json.loads((data / "out" / "profiles.json").read_text())
    entry = next(v for v in doc["goals"][0]["variants"] if v["variant_id"] == "dev_entry")
    # only postings feed a dimension here, so necessity is the lower end of the share of postings
    assert [(s["skill_id"], s["skill_name"], s["importance"], s["necessity_score"]) for s in entry["skills"]] == [("programming", "Programming", "COULD", 44)]
    assert entry["missing_dimensions"] == ["task_criticality", "explicit_requirement", "tested_in_selection", "expert_rating"]
