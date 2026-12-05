"""Guidance-only goals (docs/guidance-goals/README.md): the real goals.json and resources.csv load against the real
knowledge base, every link and date names a source in data/sources.csv, the loader refuses a broken file, and exam
pauses come only from official dates. No database needed."""

from __future__ import annotations

import csv
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from api.roadmap.guidance import exam_breaks, load_guidance, next_milestone
from api.roadmap.kb import KB, KBError, load_kb

ROOT = Path(__file__).resolve().parents[3]
KB_DIR = ROOT / "data" / "knowledge_base"
GUIDE = KB_DIR / "guidance"


@pytest.fixture(scope="module")
def real() -> KB:
    return load_kb(KB_DIR)


def test_the_four_goals_load_with_their_skills_courses_and_dates(real: KB) -> None:
    g = real.guidance
    assert set(g) == {"guide:upsc_cse", "guide:startup", "guide:higher_studies", "guide:mba_cat"}
    assert not set(g) & set(real.variants), "guided goals never become roadmap goals"
    for goal in g.values():
        assert goal.skills and goal.courses and goal.cannot_verify
        assert all(c.course_id in real.courses or c.course_id in real.minor_courses for c in goal.courses)
        assert all(t in real.topics for t in goal.tracked_topics)
        assert all(v in real.variants for v in goal.tracked_companions)


def test_every_link_and_date_has_a_source_row(real: KB) -> None:
    with (ROOT / "data" / "sources.csv").open(newline="") as f:
        sources = {r["source_id"] for r in csv.DictReader(f)}
    links = [r for rows in real.guidance_resources.values() for r in rows]
    assert len(links) >= 100
    assert all(r.url.startswith("https://") for r in links)
    assert {r.source_id for r in links} <= sources
    assert {m.source_id for goal in real.guidance.values() for m in goal.milestones} <= sources
    # each goal links its official page, and nearly every skill area has a starting link
    for goal in real.guidance.values():
        assert real.guidance_resources.get(goal.goal_id), goal.goal_id
        bare = [s.skill_id for s in goal.skills if not real.guidance_resources.get(s.skill_id) and not s.note]
        assert not bare, f"{goal.goal_id}: no link and no note for {bare}"


def test_only_verified_dates_can_be_asserted_or_paused_for(real: KB) -> None:
    upsc = real.guidance["guide:upsc_cse"]
    today = date(2026, 12, 6)
    breaks = exam_breaks(upsc, today)
    assert [(b["from"], b["to"]) for b in breaks] == [("2027-05-23", "2027-05-23"), ("2027-08-20", "2027-08-29")]
    assert all(b["kind"] == "exam" and len(b["reason"]) <= 80 for b in breaks)
    assert next_milestone(upsc, today).milestone_id == "upsc_cse_2027_notice"
    assert exam_breaks(upsc, date(2027, 9, 1)) == []
    # CAT 2027 isn't announced: its dates are expected, never a pause
    assert exam_breaks(real.guidance["guide:mba_cat"], today) == []
    assert all(m.official_status != "VERIFIED" for m in real.guidance["guide:mba_cat"].milestones)


def _broken(tmp_path: Path, change: Any) -> Path:
    folder = tmp_path / "guidance"
    shutil.copytree(GUIDE, folder)
    raw = json.loads((folder / "goals.json").read_text())
    change(raw)
    (folder / "goals.json").write_text(json.dumps(raw))
    return folder


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda r: r["goals"][0].update(id="upsc_cse"), id="no guide: prefix"),
        pytest.param(lambda r: r["goals"][0]["courses"].append({"course_id": "XX-999", "why": "x"}), id="unknown course"),
        pytest.param(lambda r: r["goals"][0]["skills"][0].update(tracked_topics=["no_such.topic"]), id="unknown topic"),
        pytest.param(lambda r: r["goals"][0]["milestones"][0].pop("source_id"), id="date without a source"),
        pytest.param(lambda r: r["goals"][0]["milestones"][0].update(official_status="CERTAIN"), id="unknown status"),
        pytest.param(lambda r: r["goals"][0].update(cannot_verify=[]), id="nothing it can't check"),
        pytest.param(lambda r: r["goals"][1].update(tracked_companions=["sde:@astronaut"]), id="unknown companion"),
    ],
)
def test_the_loader_refuses_a_broken_goal_file(real: KB, tmp_path: Path, change: Any) -> None:
    with pytest.raises(KBError):
        load_guidance(real, _broken(tmp_path, change))


def test_the_loader_refuses_a_link_for_nothing(real: KB, tmp_path: Path) -> None:
    folder = _broken(tmp_path, lambda r: None)
    with (folder / "resources.csv").open("a", newline="") as f:
        csv.writer(f).writerow(["no_such_skill", 1, "x", "https://example.org", "video", "x", "GUIDE-001", ""])
    with pytest.raises(KBError):
        load_guidance(real, folder)


def test_no_guidance_folder_means_no_guided_goals(real: KB, tmp_path: Path) -> None:
    assert load_guidance(real, tmp_path / "missing") == {}
