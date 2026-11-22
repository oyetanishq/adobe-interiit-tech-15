"""A simulated student, for the demo and the tests. It turns a roadmap into the events a
student who follows it would produce."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .kb import KB


def study(kb: KB, plan: dict, until: date, ratio: float = 1.0, stop_from: date | None = None) -> list[dict]:
    """Events for doing every entry placed before `until`. `ratio` is how long the student
    really takes compared with the module's hours. From `stop_from` on, nothing is done."""
    events: list[dict] = []
    spent: dict[str, float] = {}
    unit_done: dict[str, int] = {}
    unit_minutes = {u.unit_id: u.minutes for units in kb.units.values() for u in units}
    for day in plan["days"]:
        d = date.fromisoformat(day["date"])
        if d >= until or (stop_from is not None and d >= stop_from):
            break
        clock = datetime(d.year, d.month, d.day, 18, 0)
        for e in day["entries"]:
            if e["kind"] == "semester":
                uid = e.get("unit_id")
                clock += timedelta(minutes=e["minutes"])
                if uid is not None:
                    unit_done[uid] = unit_done.get(uid, 0) + e["minutes"]
                    if unit_done[uid] >= unit_minutes[uid]:
                        events.append({"type": "finished", "unit_id": uid, "at": clock.isoformat()})
                continue
            part = e.get("part", "1/1")
            first, last = part.split("/")[0] == "1", part.split("/")[0] == part.split("/")[1]
            took = e["minutes"] * ratio / (plan["summary"]["pace"] or 1)
            if e["kind"] == "one_shot":
                clock += timedelta(minutes=took)
                if last:
                    for mid in e["modules"]:
                        events.append({"type": "finished", "module_id": mid, "form": "one_shot", "at": clock.isoformat()})
                continue
            mid = e["module_id"]
            if first:
                events.append({"type": "started", "module_id": mid, "at": clock.isoformat()})
            clock += timedelta(minutes=took)
            spent[mid] = spent.get(mid, 0) + took
            if last:
                events.append({"type": "finished", "module_id": mid, "at": clock.isoformat(), "spent_minutes": round(spent[mid], 1)})
    return events
