from kb.normalise import Matcher, alias_problems, clean, load_aliases, load_skills

SKILLS = {"dsa": "Data structures and algorithms", "web_backend": "Web and backend development", "web_frontend": "Frontend web development", "process_control": "Process control"}
ALIASES = {
    ("sde", "node.js"): ("web_backend",),
    ("sde", "full stack"): ("web_frontend", "web_backend"),
    ("sde", "automation"): ("ignore",),
    ("chem", "automation"): ("process_control",),
    ("*", "teamwork"): ("ignore",),
}


def test_a_phrase_matches_a_skill_by_its_name_its_id_or_an_alias():
    m = Matcher(SKILLS, ALIASES)
    assert m.match("sde", "Data Structures  and Algorithms") == ("dsa",)  # the name, whatever the case and spacing
    assert m.match("sde", "web backend") == ("web_backend",)  # the id, with spaces for underscores
    assert m.match("sde", "Node.js") == ("web_backend",)
    assert m.match("sde", "full stack") == ("web_frontend", "web_backend")  # one phrase, two skills
    assert m.match("sde", "kubernetes") is None  # unknown: it waits in the candidate queue


def test_an_alias_can_differ_by_goal_and_can_mark_a_phrase_as_not_a_skill():
    m = Matcher(SKILLS, ALIASES)
    assert m.match("sde", "automation") == ()
    assert m.match("chem", "automation") == ("process_control",)
    assert m.match("other", "automation") is None
    assert m.match("sde", "teamwork") == m.match("chem", "teamwork") == ()  # "*" holds for every goal
    assert clean("  Unit   Testing ") == "unit testing"


def test_the_files_load_and_bad_aliases_are_reported(tmp_path):
    (tmp_path / "skills.csv").write_text("skill_id,name,crawl\ndsa,Data structures and algorithms,yes\n")
    (tmp_path / "aliases.csv").write_text("goal_id,phrase,skill_id\nsde,Algorithms,dsa\nsde,full stack,dsa;nope\nmars,x,ignore\n")
    skills, aliases = load_skills(tmp_path / "skills.csv"), load_aliases(tmp_path / "aliases.csv")
    assert skills == {"dsa": "Data structures and algorithms"}
    assert aliases[("sde", "algorithms")] == ("dsa",)
    assert alias_problems(skills, aliases, ["sde"]) == [
        "aliases.csv: full stack points to the skill nope, which is not in the skill list",
        "aliases.csv: x is listed for the goal mars, which is not in goals.json",
    ]
    assert load_aliases(tmp_path / "missing.csv") == {}
