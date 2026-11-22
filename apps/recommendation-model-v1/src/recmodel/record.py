"""The academic record: what the student has taken so far and how it went.

None of it is stored on the profile. The courses of each semester come from the catalogue,
and credits, SPI, CPI and backlogs are worked out from the grades. The grade scale is an
institute rule, so it is read from rules.json.
"""

from __future__ import annotations

from .enrol import courses_in
from .kb import KB


def academic_record(kb: KB, profile: dict) -> dict:
    """Every semester up to the current one, with its courses, credits and SPI.

    `ungraded` lists courses of earlier semesters that have no grade. `problems` lists what
    does not add up between the profile and the catalogue.
    """
    scale = kb.rules.get("grades", {})
    points: dict[str, int] = scale.get("points", {})
    pass_fail: dict[str, bool] = scale.get("pass_fail", {})
    programme, current = profile.get("programme"), profile.get("semester")
    grades = dict(profile.get("grades", {}))
    problems: list[str] = []
    out = {
        "student_id": profile.get("student_id"),
        "programme": programme,
        "semester": current,
        "year": None,
        "semesters": [],
        "cpi": None,
        "credits_earned": 0,
        "backlogs": [],
        "ungraded": [],
        "problems": problems,
    }
    if current is None or courses_in(kb, profile, 1) is None:
        problems.append(f"programme {programme} is not in the catalogue, so there is no record to work out")
        return out
    current = int(current)
    out["year"] = (current + 1) // 2
    if not points:
        problems.append("rules.json has no grade scale, so SPI and CPI are not worked out")

    mine = [c for c in kb.courses.values() if c.programme == programme]
    slots = {c.course_id for c in mine if c.kind == "slot"}
    with_options = {slot for c in mine for slot in c.slots}
    chosen = profile.get("electives", {})
    for slot in sorted(set(chosen) - slots):
        problems.append(f"{slot} is not an elective slot of {programme}")
    picks = [chosen[slot] for slot in sorted(chosen)]
    for option in sorted({p for p in picks if picks.count(p) > 1}):
        problems.append(f"{option} is chosen for more than one elective slot")

    all_points = all_credits = 0
    for semester in range(1, current + 1):
        taken = list(courses_in(kb, profile, semester))
        # taken by everyone, but outside the self-study load, so the enrolment leaves them out
        taken += [(c.course_id, c.name, c.credits) for c in mine if c.semester == semester and c.kind in ("activity", "summer")]
        rows, sem_points, sem_credits, registered = [], 0, 0, 0
        for cid, name, credits in taken:
            # activity courses are outside the degree's credit total, so they stay out of credits and CPI
            counts = kb.courses[cid].kind != "activity"
            grade = grades.pop(cid, None)
            if grade is None:
                status = "ungraded" if semester < current else "in progress"
                if semester < current:
                    out["ungraded"].append(cid)
                    if cid in slots and cid in with_options:
                        problems.append(f"semester {semester}: no course is recorded for the elective slot {cid}")
            elif grade in points:
                status = "passed" if points[grade] > 0 else "failed"
                if counts:
                    sem_points += points[grade] * credits
                    sem_credits += credits
            elif grade in pass_fail:
                status = "passed" if pass_fail[grade] else "failed"
            elif not points:
                status = "graded"
            else:
                status = "unknown grade"
                problems.append(f"{cid}: grade {grade} is not in the grade scale")
            if status == "failed":
                out["backlogs"].append(cid)
            if counts:
                registered += credits
                if status == "passed":
                    out["credits_earned"] += credits
            rows.append({"course_id": cid, "name": name, "credits": credits, "counts": counts, "grade": grade, "status": status})
        all_points += sem_points
        all_credits += sem_credits
        out["semesters"].append(
            {
                "semester": semester,
                "credits": registered,
                "spi": round(sem_points / sem_credits, 2) if sem_credits else None,
                "courses": rows,
            }
        )
    if all_credits:
        out["cpi"] = round(all_points / all_credits, 2)

    for cid in sorted(grades):
        if cid not in kb.courses:
            problems.append(f"{cid} has a grade but is not in the catalogue")
        else:
            problems.append(f"{cid} has a grade but is not a course this student has taken")
    return out
