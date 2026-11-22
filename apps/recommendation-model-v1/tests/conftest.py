"""A small hand-made knowledge base. Every test builds on it, changing only what it needs."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from recmodel.kb import load_kb

SKILLS = "skill_id,name\nprog,Programming\nalgo,Algorithms\nweb,Web\nnet,Networks\nmaths,Maths\n"

TOPICS = """topic_id,skill_id,name,level,order
prog.basics,prog,Basics,1,1
prog.functions,prog,Functions,2,2
algo.arrays,algo,Arrays,2,1
algo.graphs,algo,Graphs,3,2
web.http,web,HTTP,2,1
web.frameworks,web,Frameworks,2,2
web.deploy,web,Deployment,2,3
net.layers,net,Layers,1,1
net.sockets,net,Sockets,2,2
maths.logic,maths,Logic,1,1
"""

MODULES = """module_id,topic_id,title,level,minutes,order,also_topics,tags,status
prog.basics.a,prog.basics,Variables,1,60,1,,,draft
prog.basics.b,prog.basics,Loops,1,90,2,,,draft
prog.functions.a,prog.functions,Functions,2,120,1,,,draft
prog.functions.b,prog.functions,Recursion,2,120,2,,,draft
algo.arrays.a,algo.arrays,Two pointers,2,120,1,,,draft
algo.arrays.b,algo.arrays,Prefix sums,2,120,2,,,draft
algo.arrays.c,algo.arrays,Hard array problems,3,150,3,,,draft
algo.graphs.a,algo.graphs,BFS and DFS,2,150,1,,,draft
algo.graphs.b,algo.graphs,Shortest paths,3,150,2,,,draft
web.http.a,web.http,Requests and responses,1,120,1,,,draft
web.http.b,web.http,REST design,2,120,2,,,draft
web.http.c,web.http,Status codes and caching,2,90,3,,,draft
web.frameworks.a,web.frameworks,Routing,2,120,1,,,draft
web.frameworks.b,web.frameworks,Middleware,2,120,2,,,draft
web.deploy.a,web.deploy,Deploying a service,2,120,1,,,draft
net.layers.a,net.layers,The layered model,1,120,1,,,draft
net.sockets.a,net.sockets,Sockets,2,120,1,,,draft
net.sockets.b,net.sockets,Socket programming,2,120,2,,,draft
maths.logic.a,maths.logic,Logic and proofs,1,90,1,,,draft
"""

PREREQS = """from_topic,to_topic,level,status
prog.functions,algo.arrays,2,draft
net.layers,web.http,1,draft
maths.logic,algo.graphs,1,draft
"""

GOALS = {
    "variants": [
        {
            "variant_id": "dev",
            "name": "Developer",
            "skills": [
                {"skill_id": "prog", "importance": "MUST", "required_level": 2, "necessity": 100},
                {"skill_id": "algo", "importance": "MUST", "required_level": 3, "necessity": 90},
                {"skill_id": "web", "importance": "SHOULD", "required_level": 2, "necessity": 60},
                {"skill_id": "net", "importance": "COULD", "required_level": 2, "necessity": 35},
            ],
            "topic_levels": {},
        }
    ]
}

CALENDAR = {
    "terms": [
        {
            "term_id": "T1",
            "teaching_start": "2025-08-04",
            "teaching_end": "2025-10-31",
            "midsem": ["2025-09-15", "2025-09-19"],
            "endsem": ["2025-11-10", "2025-11-20"],
            "recess": [["2025-10-06", "2025-10-10"]],
            "no_class_days": [],
            "season": "odd",
        }
    ],
    "holidays": [],
}

# the same calendar with the even term that follows
CALENDAR_TWO_TERMS = {
    "terms": CALENDAR["terms"]
    + [
        {
            "term_id": "T2",
            "teaching_start": "2025-12-15",
            "teaching_end": "2026-04-10",
            "midsem": ["2026-02-09", "2026-02-13"],
            "endsem": ["2026-04-20", "2026-04-30"],
            "recess": [],
            "no_class_days": [],
            "season": "even",
        }
    ],
    "holidays": [],
}

COURSES = """course_id,programme,semester,name,ltp,credits,kind,slots,streams
P1,x,1,Intro programming,3-1-1,12,core,,
S1,x,3,Thermodynamics,3-1-0,11,core,,
S2,x,3,Fluid mechanics,2-1-0,8,core,,
S3,x,3,Cloud lab,1-0-0,3,conditional,,
S5,x,4,Reaction engineering,3-1-0,11,core,,
C5,x,5,Plant design,3-0-0,9,core,,
E5,x,5,Elective,3-0-0,9,slot,,
E5-A,x,5,Catalysis,3-0-0,9,option,E5,
E5-B,x,5,Polymers,3-0-0,9,option,E5,
H5,x,5,Honours project,0-0-10,10,honours,,
A5,x,5,Sports,0-1-3,5,activity,,
"""

COURSE_TOPICS = "course_id,topic_id,level\nP1,prog.basics,2\nS3,web.deploy,2\n"

SYLLABUS = """course_id,unit_id,title,minutes,order,before_midsem
S1,S1.u1,First law,180,1,true
S1,S1.u2,Second law,180,2,true
S1,S1.u3,Cycles,180,3,false
S1,S1.u4,Mixtures,180,4,false
S2,S2.u1,Statics,120,1,true
S2,S2.u2,Bernoulli,120,2,true
S2,S2.u3,Pipe flow,120,3,false
"""

FILES = {
    "skills.csv": SKILLS,
    "topics.csv": TOPICS,
    "modules.csv": MODULES,
    "prerequisites.csv": PREREQS,
    "courses.csv": COURSES,
    "course_topics.csv": COURSE_TOPICS,
    "syllabus.csv": SYLLABUS,
}

PROFILE = {
    "student_id": "T001",
    "programme": "x",
    "semester": 3,
    "grades": {},
    "hours": {"teaching_day_minutes": 180, "free_day_minutes": 300},
    "goal": {"variant_id": "dev", "hard_date": "2025-11-30"},
}

TODAY = date(2025, 8, 4)


# grade scale only: no credit limit, so nothing is checked unless a test passes its own rules
RULES = {"grades": {"points": {"A": 10, "B": 8, "C": 6, "D": 4, "F": 0}, "pass_fail": {"S": True, "X": False}}}


def write_kb(
    folder: Path,
    files: dict | None = None,
    goals: dict | None = None,
    calendar: dict | None = None,
    policy: dict | None = None,
    rules: dict | None = None,
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in {**FILES, **(files or {})}.items():
        (folder / name).write_text(text)
    (folder / "goals.json").write_text(json.dumps(goals or GOALS))
    (folder / "calendar.json").write_text(json.dumps(calendar or CALENDAR))
    if policy:
        (folder / "policy.json").write_text(json.dumps(policy))
    (folder / "rules.json").write_text(json.dumps(rules or RULES))
    return folder


@pytest.fixture
def kb(tmp_path):
    return load_kb(write_kb(tmp_path / "kb"))


@pytest.fixture
def profile():
    return copy.deepcopy(PROFILE)


@pytest.fixture
def today():
    return TODAY


def entries(plan: dict, kind: str | None = None) -> list[tuple[str, dict]]:
    return [(d["date"], e) for d in plan["days"] for e in d["entries"] if kind is None or e["kind"] == kind]
