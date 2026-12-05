from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "skills-content"
GRAPHS = ROOT / "skills-requirement"
TEMPLATES = ROOT / "templates"
WORK = ROOT / ".qgen"
DEFAULT_OUT = ROOT / "out"

def discover_tracks() -> tuple[str, ...]:
    """Every folder in skills-requirement/ that has a graph.db is a track (aiml, sde, chemical, cbf, …)."""
    return tuple(sorted(p.name.casefold() for p in GRAPHS.iterdir() if (p / "graph.db").is_file()))


def content_dir(track: str) -> Path:
    """skills-content/<track>/content, matching the folder name in any case (e.g. CBF for cbf)."""
    for folder in CONTENT.iterdir():
        if folder.is_dir() and folder.name.casefold() == track.casefold():
            return folder / "content"
    return CONTENT / track / "content"


def graph_dir(track: str) -> Path:
    for folder in GRAPHS.iterdir():
        if folder.is_dir() and folder.name.casefold() == track.casefold():
            return folder
    return GRAPHS / track


TRACKS = discover_tracks()
LEVELS = ("L1", "L2", "L3")
TASKS_PER_LEVEL = {"L1": 1, "L2": 2, "L3": 1}
MCQS_PER_LEVEL = 4
TASK_FORMATS = ("code", "notebook", "sql", "manual")

LEVEL_MEANING = {
    "L1": "Foundation: recall a definition, trace a small example, interpret a result, or perform one guided step.",
    "L2": "Application: apply a method to new inputs, implement it, or diagnose a common error.",
    "L3": "Transfer: choose or justify an approach when several constraints matter.",
}
DIFFICULTY = {"L1": "beginner", "L2": "beginner-intermediate", "L3": "intermediate"}

# Passages kept per skill pack.
PACK_PASSAGES = 12
PACK_PER_FILE = 3
PASSAGE_CHARS = 1500

# Drafts per slot design, and how many times a failing slot is redesigned before it is reported as a gap.
MAX_ATTEMPTS = 3
MAX_REPLACEMENTS = 2
# Independent solver attempts per check; the last one uses low reasoning.
SOLVER_EFFORTS = ("medium", "medium", "low")

# Allowed task formats per graph domain. The SQL format is reserved for the databases skill.
FORMATS_BY_DOMAIN = {
    ("sde", "Programming"): ("code", "manual"),
    ("sde", "Data structures and algorithms"): ("code", "manual"),
    ("sde", "Systems and databases"): ("code", "manual"),
    ("sde", "Operating systems"): ("code", "manual"),
    ("sde", "Parallel computing"): ("code", "manual"),
    ("sde", "Real-time systems"): ("code", "manual"),
    ("sde", "Computer networks"): ("code", "manual"),
    ("sde", "Security"): ("code", "manual"),
    ("sde", "Software engineering"): ("code", "manual"),
    # Code tasks are Python stdin/stdout programs, which can't assess JavaScript, React, Node or CSS work.
    ("sde", "Web development"): ("manual",),
    ("aiml", "Math & statistics"): ("code", "notebook"),
    ("aiml", "Probabilistic ML"): ("code", "notebook"),
    ("aiml", "Python & data"): ("notebook", "code", "manual"),
    ("aiml", "Classical ML"): ("notebook", "code", "manual"),
    ("aiml", "Recommenders & data mining"): ("notebook", "code", "manual"),
    ("aiml", "Deep learning"): ("notebook", "manual"),
    ("aiml", "NLP & LLMs"): ("notebook", "manual"),
    ("aiml", "Computer vision"): ("notebook", "manual"),
    ("aiml", "Graph ML"): ("notebook", "manual"),
    ("aiml", "Reinforcement learning"): ("notebook", "manual"),
    ("aiml", "GPU & systems"): ("code", "manual"),
    ("aiml", "MLOps & ML systems"): ("code", "manual"),
    ("aiml", "LLM apps & agents"): ("code", "manual"),
    ("aiml", "Responsible AI & career"): ("manual",),
    # Chemical engineering: calculations go in notebooks or code, judgement in written tasks. The DWSIM, OpenFOAM
    # and FreeCAD templates need simulation runners this pipeline doesn't have, so simulation skills use numeric
    # notebooks and written tasks instead.
    **{("chemical", d): ("notebook", "code", "manual") for d in (
        "bioprocess", "catalysis", "chemistry", "computing", "control", "data_science", "design", "economics",
        "energy", "fluid", "heat", "mass_transfer", "materials", "math", "numerics", "optimization", "particle",
        "petroleum", "polymer", "process", "reaction", "reactor", "separation", "thermo", "transport")},
    ("chemical", "cfd"): ("notebook", "manual"),
    ("chemical", "simulation"): ("notebook", "manual"),
    ("chemical", "environment"): ("notebook", "manual"),
    ("chemical", "safety"): ("manual", "notebook"),
    # Commerce, business and finance: numbers in notebooks or code, people and strategy in written tasks.
    **{("cbf", d): ("notebook", "code", "manual") for d in (
        "Corporate Finance", "Financial Accounting", "Managerial Accounting", "Investments & Markets",
        "Quantitative Methods", "Personal Finance & Trading", "Operations & Technology")},
    ("cbf", "Marketing"): ("manual", "notebook"),
    ("cbf", "Organizational Behavior"): ("manual",),
    ("cbf", "Business Ethics & ESG"): ("manual",),
    ("cbf", "Management & Strategy"): ("manual",),
    ("cbf", "Consulting Problem Solving"): ("manual",),
}
SQL_SKILLS = {("sde", "databases_and_sql")}


def allowed_formats(track: str, domain: str, skill_id: str) -> tuple[str, ...]:
    formats = FORMATS_BY_DOMAIN.get((track, domain), ("code", "manual"))
    if (track, skill_id) in SQL_SKILLS:
        formats = ("sql", *formats)
    return formats
