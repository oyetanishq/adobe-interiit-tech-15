"""The Placement Leak: Zentro Labs' results reached a student before they were released at 10:00 on 14 Dec 2026.

Planted (the same in both variants, so statements can name them):
- Zentro Labs is C-07 (32 LPA). Northwind Analytics, C-12, offers exactly 20 LPA (the "more than 20" boundary).
- results.pdf is released at exactly 2026-12-14 10:00:00. Before that, on results day: the placement officer
  (ST-01, office), a clerk (ST-44, office), a faculty coordinator (ST-08, from the admin block's guest Wi-Fi
  10.45.12.x, which a prefix match without the dot mistakes for hostel H1's 10.45.1), a faculty member (ST-52, from
  a lab), student coordinator **Varun Pillai** (ST-31, from hostel H4's network) and **Sahil Verma** (R-2210, a
  student, also from H4). The officer also opened it the evening before, and opened results_draft.xlsx at 08:00.
- Varun sits on panels P-09 and P-19. Sahil (EE, CGPA 7.12, hostel H4) is interviewed by Varun's panels three
  times (four in the hidden variant), once in Zentro's round 2. His Zentro record shows an 'offer' on his round-2
  row, recorded at 10:03 on results day, with no round-3 interview.
- Zentro offers otherwise go to the top three CGPAs of each branch among the students it interviewed. In EE two
  students tie for third (9.40) and both get offers.
- Decoys: a portal glitch re-recorded some round-1 rows at 11:3x on results day; one offer was revoked later
  that day; a pre-placement offer (round 1, 20 Nov) went to an intern who was never interviewed.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lib.world import Rng, Table  # noqa: E402

D = dt.datetime
RESULTS = D(2026, 12, 14, 10, 0, 0)
BRANCHES = ["CSE", "ECE", "EE", "ME", "CH", "CE", "MnC"]
COMPANY_NAMES = [
    "Orbitly", "Quanta Forge", "Bluecrest Systems", "Lumen Grid", "Pinewood Finance", "Kestrel Robotics", "Saffron Retail",
    "Tidewater Energy", "Nimbus Data", "Granite Logistics", "Helix Biotech", "Ember Games", "Coral Networks",
    "Vantage Motors", "Mosaic Health", "Arcadia Chips", "Fernhill Consulting", "Redwood Capital", "Cobalt Mining",
    "Monarch Foods", "Stratus Cloud", "Indigo Textiles", "Polaris Aero", "Juniper Pharma", "Silverline Rail",
    "Beacon Insurance", "Crescent Steel", "Aurora Semis", "Lattice AI", "Meridian Ports", "Oakleaf Media",
    "Summit Cement", "Zephyr Mobility", "Harbor Shipping", "Prism Optics", "Cascade Water", "Ironclad Security",
]
SECTORS = ["tech", "finance", "core", "consulting", "analytics", "manufacturing"]
HOSTELS = [f"H{i}" for i in range(1, 9)]
NETWORKS = [(f"10.45.{i}", f"Hostel H{i}", "hostel") for i in range(1, 9)] + [
    ("10.90.2", "Placement Office", "office"), ("10.45.12", "Admin Block guest Wi-Fi", "office"),
    ("10.52.4", "ML Lab", "lab"), ("10.52.7", "Data Lab", "lab"),
]
ZENTRO, NORTHWIND = "C-07", "C-12"
SAHIL = ("R-2210", "Sahil Verma", "EE", 7.12, "H4")
EE_TOP = [("R-2301", "Gauri Hegde", 9.71), ("R-2302", "Mihir Chandra", 9.55), ("R-2303", "Jaya Reddy", 9.40), ("R-2304", "Eshan Sinha", 9.40)]
INTERN = ("R-1777", "Pallavi Fernandes", "CSE", 8.9, "H2")
FAST = ("R-1888", "Yash Agarwal", "CSE", 9.62, "H6")  # a fast-track offer on 10 Dec, before results day
STAFF = [
    ("ST-01", "Deepa Kulkarni", "placement officer", "Placement Cell"),
    ("ST-08", "Nikhil Saxena", "faculty coordinator", "EE"),
    ("ST-31", "Varun Pillai", "student coordinator", "CSE"),
    ("ST-44", "Uma Shetty", "clerk", None),
    ("ST-52", "Kavya Nair", "faculty coordinator", "CSE"),
]
PLANTED_NAMES = [SAHIL[1], INTERN[1], FAST[1]] + [x[1] for x in EE_TOP] + [s[1] for s in STAFF]


def build(variant: str) -> dict[str, Table]:
    rng = Rng(f"placement-leak:{variant}")
    rng.reserve(*PLANTED_NAMES)
    hidden = variant == "hidden"

    students = Table(["student_id", "name", "branch", "cgpa", "hostel"])
    companies = Table(["company_id", "name", "sector", "ctc_lpa"])
    apps = Table(["app_id", "student_id", "company_id", "round", "status", "recorded_at"])
    interviews = Table(["interview_id", "student_id", "company_id", "round", "panel_id", "slot_at"])
    panels = Table(["panel_id", "staff_id", "room"])
    staff = Table(["staff_id", "name", "role", "dept"])
    log = Table(["user_id", "resource", "accessed_at", "ip"])
    nets = Table(["ip_prefix", "place", "kind"])
    for n in NETWORKS:
        nets.add(*n)

    # ---------------------------------------------------------------- people and companies
    people: list[list] = [list(SAHIL), list(INTERN), list(FAST)] + [[i, n, "EE", g, rng.choice(HOSTELS)] for i, n, g in EE_TOP]
    planted_ids = {p[0] for p in people}
    ids = [i for i in rng.sample(range(1000, 2999), 420 if hidden else 300) if f"R-{i}" not in planted_ids][: (380 if hidden else 270)]
    for i in ids:
        people.append([f"R-{i}", rng.name(), rng.choice(BRANCHES), round(rng.uniform(6.0, 9.3), 2), rng.choice(HOSTELS)])
    people.sort(key=lambda p: p[0])
    by_id = {p[0]: p for p in people}  # written to `students` at the end, after Zentro's EE grades are capped

    n_comp = 38 if hidden else 30
    names = rng.sample([n for n in COMPANY_NAMES], n_comp - 2)
    comp_rows = [(ZENTRO, "Zentro Labs", "tech", 32.0), (NORTHWIND, "Northwind Analytics", "analytics", 20.0)]
    cids = [f"C-{k:02d}" for k in range(1, n_comp + 1) if f"C-{k:02d}" not in (ZENTRO, NORTHWIND)]
    for cid, name in zip(cids, names):
        ctc = None if rng.random() < 0.1 else round(rng.uniform(6, 45), 1)
        while ctc == 20.0:
            ctc = round(rng.uniform(6, 45), 1)
        comp_rows.append((cid, name, rng.choice(SECTORS), ctc))
    comp_rows.sort()
    for c in comp_rows:
        companies.add(*c)
    others = [c[0] for c in comp_rows if c[0] != ZENTRO]

    for s in STAFF:
        staff.add(*s)
    extra_staff = []
    for k in range(10, 30):
        sid = f"ST-{k:02d}"
        extra_staff.append(sid)
        staff.add(sid, rng.name(), rng.choice(["faculty coordinator", "student coordinator", "faculty coordinator"]), rng.choice(BRANCHES))
    staff.rows.sort(key=lambda r: r[0])
    panel_staff = {"P-09": "ST-31", "P-19": "ST-31", "P-03": "ST-08", "P-05": "ST-52"}
    for k in range(1, 25):
        pid = f"P-{k:02d}"
        panel_staff.setdefault(pid, rng.choice(extra_staff))
    for pid in sorted(panel_staff):
        panels.add(pid, panel_staff[pid], f"LHC-{rng.randint(101, 320)}")
    noise_panels = [p for p in panel_staff if panel_staff[p] != "ST-31"]

    # ---------------------------------------------------------------- applications and interviews
    app_rows: list[list] = []
    iv_rows: list[list] = []

    def row(sid: str, cid: str, rnd: int, status: str, at: D) -> None:
        app_rows.append([sid, cid, rnd, status, at])

    def interview(sid: str, cid: str, rnd: int, panel: str, at: D) -> None:
        iv_rows.append([sid, cid, rnd, panel, at])

    def results_time() -> D:
        return RESULTS + dt.timedelta(minutes=rng.randint(5, 150))

    zentro_iv: list[str] = []  # students Zentro interviewed (round 2) and whose outcome the rule decides
    for p in people:
        sid = p[0]
        if sid in (SAHIL[0], INTERN[0], FAST[0]) or sid in {x[0] for x in EE_TOP}:
            continue
        for cid in rng.sample(others, rng.randint(2, 5)) + ([ZENTRO] if rng.random() < 0.3 else []):
            r1 = rng.moment(D(2026, 11, 2, 9), D(2026, 11, 10, 18))
            if rng.random() < 0.45:
                row(sid, cid, 1, "rejected", r1)
                continue
            row(sid, cid, 1, "cleared", r1)
            r2 = rng.moment(D(2026, 11, 20, 9), D(2026, 12, 4, 17))
            interview(sid, cid, 2, rng.choice(noise_panels), r2)
            if cid == ZENTRO:
                row(sid, cid, 2, "cleared", r2 + dt.timedelta(hours=3))
                zentro_iv.append(sid)
                continue
            if rng.random() < 0.5:
                row(sid, cid, 2, "rejected", r2 + dt.timedelta(hours=3))
                continue
            row(sid, cid, 2, "cleared", r2 + dt.timedelta(hours=3))
            interview(sid, cid, 3, rng.choice(noise_panels), rng.moment(D(2026, 12, 7, 9), D(2026, 12, 11, 17)))
            row(sid, cid, 3, "offer" if rng.random() < 0.55 else "rejected", results_time())

    # Zentro's rule: round 3 for everyone it interviewed; offers to the top three CGPAs per branch (ties share).
    for sid, _, g in EE_TOP + [(FAST[0], FAST[1], FAST[3])]:
        r2 = rng.moment(D(2026, 11, 20, 9), D(2026, 12, 4, 17))
        row(sid, ZENTRO, 1, "cleared", rng.moment(D(2026, 11, 2, 9), D(2026, 11, 10, 18)))
        interview(sid, ZENTRO, 2, rng.choice(noise_panels), r2)
        row(sid, ZENTRO, 2, "cleared", r2 + dt.timedelta(hours=3))
        zentro_iv.append(sid)
    ee_cap = 9.3  # noise EE interviewees stay below the planted top four
    for sid in zentro_iv:
        if by_id[sid][2] == "EE" and by_id[sid][3] > ee_cap and sid not in {x[0] for x in EE_TOP}:
            by_id[sid][3] = ee_cap
    by_branch: dict[str, list[str]] = {}
    for sid in zentro_iv:
        by_branch.setdefault(by_id[sid][2], []).append(sid)
    offers: set[str] = set()
    for sids in by_branch.values():
        for s in sids:
            rank = 1 + sum(1 for t in sids if by_id[t][3] > by_id[s][3])
            if rank <= 3:
                offers.add(s)
    for sid in zentro_iv:
        if sid == FAST[0]:  # fast-tracked: an offer on his round-2 row on 10 Dec, no round 3
            row(sid, ZENTRO, 2, "offer", D(2026, 12, 10, 15, 0))
            continue
        interview(sid, ZENTRO, 3, rng.choice(noise_panels), rng.moment(D(2026, 12, 7, 9), D(2026, 12, 11, 17)))
        row(sid, ZENTRO, 3, "offer" if sid in offers else "rejected", results_time())
    revoked = min(o for o in offers if o not in {x[0] for x in EE_TOP} and o != FAST[0])
    row(revoked, ZENTRO, 3, "revoked", D(2026, 12, 14, 15, 20))

    # the intern's pre-placement offer: round 1, 20 Nov, no interviews
    row(INTERN[0], ZENTRO, 1, "offer", D(2026, 11, 20, 12, 0))
    for cid in rng.sample(others, 2):
        row(INTERN[0], cid, 1, "rejected", rng.moment(D(2026, 11, 2, 9), D(2026, 11, 10, 18)))

    # Sahil: three interviews with Varun's panels (four in hidden), and the round-2 'offer'
    row(SAHIL[0], ZENTRO, 1, "cleared", D(2026, 11, 5, 11, 20))
    interview(SAHIL[0], ZENTRO, 2, "P-09", D(2026, 11, 28, 15, 0))
    row(SAHIL[0], ZENTRO, 2, "cleared", D(2026, 11, 28, 18, 0))
    row(SAHIL[0], ZENTRO, 2, "offer", D(2026, 12, 14, 10, 11 if hidden else 3, 0))
    for k, cid in enumerate(rng.sample([c for c in others if c != NORTHWIND], 3 if hidden else 2)):
        row(SAHIL[0], cid, 1, "cleared", D(2026, 11, 6 + k, 10, 0))
        interview(SAHIL[0], cid, 2, "P-19" if k % 2 == 0 else "P-09", D(2026, 11, 24 + k, 11, 0))
        row(SAHIL[0], cid, 2, "rejected", D(2026, 11, 24 + k, 14, 0))

    # the portal glitch: some round-1 rows recorded again on results day
    for r in rng.sample([r for r in app_rows if r[2] == 1 and r[3] == "cleared"], 40 if hidden else 30):
        app_rows.append([r[0], r[1], 1, r[3], D(2026, 12, 14, 11, 30) + dt.timedelta(seconds=rng.randint(0, 900))])
    for r in [r for r in app_rows if r[1] == ZENTRO and r[2] == 1 and r[0] in sorted(offers)[:3]]:
        app_rows.append([r[0], r[1], 1, r[3], D(2026, 12, 14, 11, 41)])

    app_rows.sort(key=lambda r: (r[4], r[0]))
    for i, r in enumerate(app_rows, start=70001):
        apps.add(i, *r)
    iv_rows.sort(key=lambda r: (r[4], r[0]))
    for i, r in enumerate(iv_rows, start=501):
        interviews.add(i, *r)

    # ---------------------------------------------------------------- the access log
    shift = -dt.timedelta(minutes=7 if hidden else 0)
    events: list[list] = []
    everyone = [p[0] for p in people]
    hostel_of = {p[0]: p[4] for p in people}

    def home_ip(sid: str) -> str:
        return f"10.45.{hostel_of[sid][1:]}.{rng.randint(2, 250)}"

    for _ in range(2600 if hidden else 1900):
        sid = rng.choice(everyone)
        res = rng.choice(["schedule.pdf", "company_list.xlsx", "results.pdf", "results.pdf", "results.pdf", "faq.html"])
        at = rng.moment(RESULTS, D(2026, 12, 14, 23, 0)) if res == "results.pdf" else rng.moment(D(2026, 11, 1, 8), D(2026, 12, 14, 23))
        events.append([sid, res, at, home_ip(sid)])
    for _ in range(120):
        sid = rng.choice(extra_staff)
        events.append([sid, rng.choice(["schedule.pdf", "panel_sheet.xlsx", "company_list.xlsx"]), rng.moment(D(2026, 11, 1, 8), D(2026, 12, 14, 18)), f"10.90.2.{rng.randint(2, 99)}"])
    planted = [
        ["ST-01", "results.pdf", D(2026, 12, 13, 18, 30, 0), "10.90.2.10"],
        ["ST-01", "results_draft.xlsx", D(2026, 12, 14, 8, 0, 0), "10.90.2.10"],
        ["ST-31", "results.pdf", D(2026, 12, 14, 8, 12, 41) + shift, "10.45.4.77"],
        ["ST-01", "results.pdf", D(2026, 12, 14, 9, 5, 12) + shift, "10.90.2.10"],
        ["ST-52", "results.pdf", D(2026, 12, 14, 9, 10, 3) + shift, "10.52.4.18"],
        ["ST-44", "results.pdf", D(2026, 12, 14, 9, 20, 30) + shift, "10.90.2.33"],
        ["ST-08", "results.pdf", D(2026, 12, 14, 9, 40, 9) + shift, "10.45.12.40"],
        [SAHIL[0], "results.pdf", D(2026, 12, 14, 9, 58, 2) + shift, "10.45.4.120"],
        [rng.choice(everyone), "results.pdf", RESULTS, "10.45.6.31"],
        ["ST-31", "results.pdf", D(2026, 12, 14, 14, 2, 0), "10.45.4.77"],
    ]
    events += planted
    events.sort(key=lambda e: (e[2], e[0]))
    for e in events:
        log.add(*e)
    for p in people:
        students.add(*p)

    return {"students": students, "companies": companies, "applications": apps, "interviews": interviews,
            "panels": panels, "staff": staff, "access_log": log, "networks": nets}
