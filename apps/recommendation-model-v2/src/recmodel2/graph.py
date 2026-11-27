"""The knowledge graph in one SQLite file.

`build_graph` compiles the hand-edited seed files into the file. `load_graph` reads it back as
v1's knowledge-base object plus the quiz bank, so v1's code runs on it unchanged. The file holds
no student data: it is built before any profile is seen.

Nodes: skill, topic, module, course, unit, variant, item (a quiz question), passage.
Edges (src -> dst):
    part_of      module -> topic, topic -> skill
    depends_on   topic -> the topic it needs first, with the level needed
    covers       course -> topic, with the level taught
    requires     variant -> skill, with importance, required level and necessity
    unit_of      syllabus unit -> course
    tests        item -> topic, with the level tested
    cites        item -> passage, with the quoted words
Every edge has a status. Only a `depends_on` edge whose status is in the policy's
`blocking_statuses` holds anything back.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from recmodel import kb as v1kb
from recmodel.kb import KB, Course, GoalSkill, KBError, Module, Term, Topic, TopicEdge, Unit, Variant
from recmodel.policy import load_policy

from . import bank
from .settings import with_v2

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE documents (name TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE nodes (
    id   TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    data TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE edges (
    src        TEXT NOT NULL REFERENCES nodes(id),
    dst        TEXT NOT NULL REFERENCES nodes(id),
    kind       TEXT NOT NULL,
    level      INTEGER,
    status     TEXT NOT NULL DEFAULT 'approved',
    source     TEXT NOT NULL DEFAULT '',
    quote      TEXT NOT NULL DEFAULT '',
    confidence REAL,
    data       TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (src, dst, kind)
);
CREATE INDEX nodes_kind ON nodes(kind);
CREATE INDEX edges_dst ON edges(dst, kind);
CREATE INDEX edges_kind ON edges(kind);
"""

EDGE_STATUSES = ("approved", "draft", "proposed", "assumed", "rejected")


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [c.strip() for c in next(reader)]
        return [dict(zip(header, [c.strip() for c in row])) for row in reader if any(c.strip() for c in row)]


def _split(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(";") if v.strip()]


def _nid(kind: str, ident: str) -> str:
    return f"{kind}:{ident}"


def _bare(node_id: str) -> str:
    return node_id.split(":", 1)[1]


@dataclass
class Graph:
    kb: KB
    items: dict[str, bank.Item] = field(default_factory=dict)
    passages: dict[str, bank.Passage] = field(default_factory=dict)
    by_topic_level: dict[tuple[str, int], tuple[str, ...]] = field(default_factory=dict)
    proposed: list[dict] = field(default_factory=list)  # prerequisite edges that do not block
    path: Path | None = None
    content_hash: str = ""

    @property
    def v2(self) -> dict:
        return self.kb.policy["v2"]

    def count(self, topic_id: str, level: int) -> int:
        return len(self.by_topic_level.get((topic_id, level), ()))

    def query(self, sql: str, params: tuple = ()) -> list[tuple]:
        """Run a read-only query on the file."""
        if self.path is None:
            raise ValueError("this graph was not loaded from a file")
        con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def prerequisite_topics(self, topic_id: str, all_levels_up: bool = False) -> list[tuple[str, int]]:
        """(topic, level needed) for the blocking prerequisites of a topic. With `all_levels_up`,
        also the prerequisites of those, to the root."""
        marks = ",".join("?" for _ in self.v2["blocking_statuses"])
        statuses = tuple(self.v2["blocking_statuses"])
        if not all_levels_up:
            sql = f"SELECT dst, level FROM edges WHERE kind='depends_on' AND src=? AND status IN ({marks}) ORDER BY dst"
            rows = self.query(sql, (_nid("topic", topic_id), *statuses))
        else:
            sql = f"""
                WITH RECURSIVE up(topic, level) AS (
                    SELECT dst, level FROM edges WHERE kind='depends_on' AND src=? AND status IN ({marks})
                    UNION
                    SELECT e.dst, e.level FROM edges e JOIN up ON e.src = up.topic
                    WHERE e.kind='depends_on' AND e.status IN ({marks})
                )
                SELECT topic, MAX(level) FROM up GROUP BY topic ORDER BY topic"""
            rows = self.query(sql, (_nid("topic", topic_id), *statuses, *statuses))
        return [(_bare(t), int(level)) for t, level in rows]


def build_graph(out: str | Path, v1_seed: str | Path, v2_seed: str | Path) -> dict:
    """Compile the seed files into `out`. Returns a few counts. Raises KBError on a broken seed."""
    v1_seed, v2_seed, out = Path(v1_seed), Path(v2_seed), Path(out)
    if not v1_seed.is_dir():
        raise KBError("NO_SEED", f"seed folder not found: {v1_seed}")

    policy = load_policy(v1_seed / "policy.json")
    v2_policy = v2_seed / "policy.json"
    if v2_policy.exists():
        for key, value in json.loads(v2_policy.read_text()).items():
            policy[key] = value
    policy = with_v2(policy)

    nodes: list[tuple[str, str, str, dict]] = []
    edges: list[dict] = []

    def node(nid: str, kind: str, name: str, data: dict) -> None:
        # the position keeps dictionaries in seed-file order when loaded: v1 breaks some ties by it
        nodes.append((nid, kind, name, dict(data, position=len(nodes))))

    def edge(src, dst, kind, level=None, status="approved", source="", quote="", confidence=None, data=None):
        if status not in EDGE_STATUSES:
            raise KBError("BAD_STATUS", f"edge {src} -> {dst} has status {status}")
        edges.append(
            {"src": src, "dst": dst, "kind": kind, "level": level, "status": status, "source": source, "quote": quote, "confidence": confidence, "data": data or {}}
        )

    for r in _rows(v1_seed / "skills.csv"):
        node(_nid("skill", r["skill_id"]), "skill", r["name"], {})
    for r in _rows(v1_seed / "topics.csv"):
        node(_nid("topic", r["topic_id"]), "topic", r["name"], {"level": int(r["level"]), "order": int(r["order"])})
        edge(_nid("topic", r["topic_id"]), _nid("skill", r["skill_id"]), "part_of")
    for r in _rows(v1_seed / "modules.csv"):
        data = {
            "level": int(r["level"]),
            "minutes": int(r["minutes"]),
            "order": int(r["order"]),
            "tags": _split(r.get("tags", "")),
            "status": r.get("status") or "draft",
            "source": r.get("source", ""),
        }
        node(_nid("module", r["module_id"]), "module", r["title"], data)
        edge(_nid("module", r["module_id"]), _nid("topic", r["topic_id"]), "part_of")
        for also in _split(r.get("also_topics", "")):
            edge(_nid("module", r["module_id"]), _nid("topic", also), "part_of", data={"also": True})
    for r in _rows(v1_seed / "prerequisites.csv"):
        # v1 writes "from_topic comes before to_topic"; the edge says "to_topic depends on from_topic"
        edge(
            _nid("topic", r["to_topic"]),
            _nid("topic", r["from_topic"]),
            "depends_on",
            level=int(r.get("level") or 2),
            status=r.get("status") or "draft",
            source="seed/prerequisites.csv",
            quote=r.get("note", ""),
        )
    for r in _rows(v2_seed / "proposed_edges.csv"):
        # proposals never replace a hand-written edge
        key = (_nid("topic", r["topic"]), _nid("topic", r["needs"]))
        if any(e["kind"] == "depends_on" and (e["src"], e["dst"]) == key for e in edges):
            continue
        edge(
            key[0],
            key[1],
            "depends_on",
            level=int(r.get("level") or 2),
            status=r.get("status") or "proposed",
            source=r.get("source", ""),
            quote=r.get("quote", ""),
            confidence=float(r["confidence"]) if r.get("confidence") else None,
            data={"support": r.get("support", "")},
        )

    goals_path = v1_seed / "goals.json"
    for v in json.loads(goals_path.read_text())["variants"] if goals_path.exists() else []:
        node(_nid("variant", v["variant_id"]), "variant", v.get("name", v["variant_id"]), {"topic_levels": v.get("topic_levels", {}), "status": v.get("status", "")})
        for position, s in enumerate(v["skills"]):
            edge(
                _nid("variant", v["variant_id"]),
                _nid("skill", s["skill_id"]),
                "requires",
                level=int(s["required_level"]),
                data={"importance": s["importance"], "necessity": int(s["necessity"]), "position": position},
            )

    for r in _rows(v1_seed / "courses.csv"):
        data = {
            "programme": r["programme"],
            "semester": int(r["semester"]),
            "credits": int(r["credits"]),
            "ltp": r.get("ltp", ""),
            "kind": r.get("kind") or "core",
            "slots": _split(r.get("slots", "")),
            "streams": _split(r.get("streams", "")),
        }
        node(_nid("course", r["course_id"]), "course", r["name"], data)
    for r in _rows(v1_seed / "course_topics.csv"):
        edge(_nid("course", r["course_id"]), _nid("topic", r["topic_id"]), "covers", level=int(r["level"]), status=r.get("status") or "approved", quote=r.get("note", ""))
    for r in _rows(v1_seed / "syllabus.csv"):
        data = {"minutes": int(r["minutes"]), "order": int(r["order"]), "before_midsem": r["before_midsem"].lower() in ("1", "true", "yes")}
        node(_nid("unit", r["unit_id"]), "unit", r["title"], data)
        edge(_nid("unit", r["unit_id"]), _nid("course", r["course_id"]), "unit_of")

    # the quiz bank
    passages = bank.load_passages(v2_seed / "quiz/passages.jsonl")
    items = bank.load_items(v2_seed / "quiz/items")
    topic_levels: dict[str, set[int]] = {}
    for nid, kind, _, data in nodes:
        if kind == "topic":
            topic_levels.setdefault(_bare(nid), set())
    for r in _rows(v1_seed / "modules.csv"):
        topic_levels.setdefault(r["topic_id"], set()).add(int(r["level"]))
    problems = bank.check_items(items, passages, topic_levels)
    if problems:
        raise KBError("BAD_QUIZ_BANK", "; ".join(problems[:5]) + (f" (and {len(problems) - 5} more)" if len(problems) > 5 else ""))
    from .gate import held, load_judgements  # here, so the graph module does not pull in the model client

    out_of_service = held(items, load_judgements(v2_seed / "quiz/judgements"))
    for p in passages.values():
        node(_nid("passage", p.passage_id), "passage", p.title, {"url": p.url, "revid": p.revid, "licence": p.licence, "text": p.text})
    for it in items:
        data = {"stem": it.stem, "options": list(it.options), "answer": it.answer, "status": it.status, "written_by": it.written_by}
        if it.item_id in out_of_service:
            data.update(status="held", held_because=out_of_service[it.item_id])
        node(_nid("item", it.item_id), "item", it.item_id, data)
        edge(_nid("item", it.item_id), _nid("topic", it.topic_id), "tests", level=it.level)
        for also in it.also_topics:
            if also != it.topic_id:
                edge(_nid("item", it.item_id), _nid("topic", also), "tests", level=None, data={"also": True})
        edge(_nid("item", it.item_id), _nid("passage", it.passage_id), "cites", quote=it.quote)

    known = {n[0] for n in nodes}
    if len(known) != len(nodes):
        seen: set[str] = set()
        twice = sorted({n[0] for n in nodes if n[0] in seen or seen.add(n[0])})
        raise KBError("DUPLICATE_ID", ", ".join(twice[:5]))
    for e in edges:
        for end in (e["src"], e["dst"]):
            if end not in known:
                raise KBError("UNKNOWN_NODE", f"{e['kind']} edge names {end}")

    documents = {
        "policy": policy,
        "calendar": json.loads((v2_seed / "calendar.json").read_text()) if (v2_seed / "calendar.json").exists() else {"terms": [], "holidays": []},
        "rules": json.loads((v1_seed / "rules.json").read_text()) if (v1_seed / "rules.json").exists() else {},
    }

    node_rows = sorted((nid, kind, name, json.dumps(data, sort_keys=True, ensure_ascii=False)) for nid, kind, name, data in nodes)
    edge_rows = sorted(
        (e["src"], e["dst"], e["kind"], e["level"], e["status"], e["source"], e["quote"], e["confidence"], json.dumps(e["data"], sort_keys=True, ensure_ascii=False))
        for e in edges
    )
    if len({r[:3] for r in edge_rows}) != len(edge_rows):
        raise KBError("DUPLICATE_EDGE", "the same edge is written twice")
    doc_rows = sorted((name, json.dumps(body, sort_keys=True, ensure_ascii=False)) for name, body in documents.items())
    content_hash = hashlib.sha256(json.dumps([node_rows, edge_rows, doc_rows], ensure_ascii=False).encode("utf-8")).hexdigest()

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO nodes VALUES (?,?,?,?)", node_rows)
        con.executemany("INSERT INTO edges VALUES (?,?,?,?,?,?,?,?,?)", edge_rows)
        con.executemany("INSERT INTO documents VALUES (?,?)", doc_rows)
        con.executemany("INSERT INTO meta VALUES (?,?)", [("schema_version", str(SCHEMA_VERSION)), ("content_hash", content_hash)])
        con.commit()
    finally:
        con.close()
    tmp.replace(out)

    graph = load_graph(out)  # also runs v1's validation and cycle check
    kinds: dict[str, int] = {}
    for _, kind, _, _ in node_rows:
        kinds[kind] = kinds.get(kind, 0) + 1
    return {
        "path": str(out),
        "nodes": kinds,
        "edges": len(edge_rows),
        "blocking_prerequisites": len(graph.kb.edges),
        "proposed_prerequisites": len(graph.proposed),
        "questions": len(graph.items),
        "questions_held": sum(1 for it in graph.items.values() if it.status == "held"),
        "content_hash": content_hash,
    }


def load_graph(path: str | Path) -> Graph:
    path = Path(path)
    if not path.exists():
        raise KBError("NO_GRAPH", f"graph file not found: {path}. Run `recmodel2 build`.")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        if int(meta.get("schema_version", 0)) != SCHEMA_VERSION:
            raise KBError("OLD_GRAPH", f"{path} was built by another version. Run `recmodel2 build`.")
        docs = {name: json.loads(body) for name, body in con.execute("SELECT name, body FROM documents")}
        nodes = [(nid, kind, name, json.loads(data)) for nid, kind, name, data in con.execute("SELECT id, kind, name, data FROM nodes")]
        nodes.sort(key=lambda n: (n[3].get("position", 0), n[0]))
        edges = [
            {"src": s, "dst": d, "kind": k, "level": lv, "status": st, "source": so, "quote": q, "confidence": c, "data": json.loads(da)}
            for s, d, k, lv, st, so, q, c, da in con.execute("SELECT src, dst, kind, level, status, source, quote, confidence, data FROM edges ORDER BY src, dst, kind")
        ]
    finally:
        con.close()

    policy = with_v2(docs["policy"])
    blocking = set(policy["v2"]["blocking_statuses"])
    by_kind: dict[str, list[dict]] = {}
    for e in edges:
        by_kind.setdefault(e["kind"], []).append(e)

    skills = {_bare(nid): name for nid, kind, name, _ in nodes if kind == "skill"}
    topic_skill = {_bare(e["src"]): _bare(e["dst"]) for e in by_kind.get("part_of", []) if e["src"].startswith("topic:")}
    topics = {
        _bare(nid): Topic(_bare(nid), topic_skill[_bare(nid)], name, int(data["level"]), int(data["order"]))
        for nid, kind, name, data in nodes
        if kind == "topic"
    }
    module_topic: dict[str, str] = {}
    module_also: dict[str, list[str]] = {}
    for e in by_kind.get("part_of", []):
        if e["src"].startswith("module:"):
            if e["data"].get("also"):
                module_also.setdefault(_bare(e["src"]), []).append(_bare(e["dst"]))
            else:
                module_topic[_bare(e["src"])] = _bare(e["dst"])
    modules = {
        _bare(nid): Module(
            _bare(nid),
            module_topic[_bare(nid)],
            name,
            int(data["level"]),
            int(data["minutes"]),
            int(data["order"]),
            tuple(sorted(module_also.get(_bare(nid), []))),
            tuple(data.get("tags", [])),
            data.get("status", "draft"),
        )
        for nid, kind, name, data in nodes
        if kind == "module"
    }

    kb_edges: list[TopicEdge] = []
    proposed: list[dict] = []
    for e in by_kind.get("depends_on", []):
        topic, needs = _bare(e["src"]), _bare(e["dst"])
        if e["status"] in blocking:
            kb_edges.append(TopicEdge(needs, topic, int(e["level"] or 2), e["status"]))
        else:
            proposed.append({"topic": topic, "needs": needs, "level": e["level"], "status": e["status"], "source": e["source"], "quote": e["quote"], "confidence": e["confidence"], **e["data"]})
    kb_edges.sort(key=lambda e: (e.src, e.dst))

    variants: dict[str, Variant] = {}
    for nid, kind, name, data in nodes:
        if kind != "variant":
            continue
        reqs = sorted((e for e in by_kind.get("requires", []) if e["src"] == nid), key=lambda e: e["data"]["position"])
        gs = {_bare(e["dst"]): GoalSkill(_bare(e["dst"]), e["data"]["importance"], int(e["level"]), int(e["data"]["necessity"])) for e in reqs}
        variants[_bare(nid)] = Variant(_bare(nid), name, gs, {k: int(v) for k, v in data.get("topic_levels", {}).items()})

    courses = {
        _bare(nid): Course(
            _bare(nid), data["programme"], int(data["semester"]), name, int(data["credits"]), data.get("ltp", ""), data.get("kind", "core"), tuple(data.get("slots", [])), tuple(data.get("streams", []))
        )
        for nid, kind, name, data in nodes
        if kind == "course"
    }
    course_topics: dict[str, dict[str, int]] = {}
    for e in by_kind.get("covers", []):
        course_topics.setdefault(_bare(e["src"]), {})[_bare(e["dst"])] = int(e["level"])
    unit_course = {_bare(e["src"]): _bare(e["dst"]) for e in by_kind.get("unit_of", [])}
    units: dict[str, list[Unit]] = {}
    for nid, kind, name, data in nodes:
        if kind == "unit":
            cid = unit_course[_bare(nid)]
            units.setdefault(cid, []).append(Unit(cid, _bare(nid), name, int(data["minutes"]), int(data["order"]), bool(data["before_midsem"])))
    for course_units in units.values():
        course_units.sort(key=lambda u: (u.order, u.unit_id))

    cal = docs.get("calendar") or {"terms": [], "holidays": []}
    d = date.fromisoformat
    terms = sorted(
        (
            Term(
                t["term_id"],
                d(t["teaching_start"]),
                d(t["teaching_end"]),
                (d(t["midsem"][0]), d(t["midsem"][1])),
                (d(t["endsem"][0]), d(t["endsem"][1])),
                tuple((d(a), d(b)) for a, b in t.get("recess", [])),
                frozenset(d(x) for x in t.get("no_class_days", [])),
                t.get("season", "odd"),
            )
            for t in cal["terms"]
        ),
        key=lambda t: t.teaching_start,
    )
    kb = KB(skills, topics, modules, kb_edges, variants, courses, course_topics, units, terms, frozenset(d(x) for x in cal.get("holidays", [])), policy)
    kb.rules = docs.get("rules") or {}
    # v1's own checks and its module-level prerequisite graph, so both engines read the seed the same way
    v1kb._validate(kb)
    v1kb._derive(kb)

    passage_nodes = {_bare(nid): (name, data) for nid, kind, name, data in nodes if kind == "passage"}
    passages = {
        pid: bank.Passage(pid, name, data["url"], int(data["revid"]), data["licence"], data["text"]) for pid, (name, data) in passage_nodes.items()
    }
    tests: dict[str, tuple[str, int]] = {}
    also_tests: dict[str, list[str]] = {}
    for e in by_kind.get("tests", []):
        if e["data"].get("also"):
            also_tests.setdefault(_bare(e["src"]), []).append(_bare(e["dst"]))
        else:
            tests[_bare(e["src"])] = (_bare(e["dst"]), int(e["level"]))
    cites = {_bare(e["src"]): (_bare(e["dst"]), e["quote"]) for e in by_kind.get("cites", [])}
    items: dict[str, bank.Item] = {}
    for nid, kind, _, data in nodes:
        if kind != "item":
            continue
        iid = _bare(nid)
        topic, level = tests[iid]
        passage_id, quote = cites[iid]
        items[iid] = bank.Item(
            iid, topic, level, data["stem"], tuple(data["options"]), int(data["answer"]), passage_id, quote, tuple(sorted(also_tests.get(iid, []))), data.get("status", "draft"), data.get("written_by", "")
        )
    by_topic_level: dict[tuple[str, int], list[str]] = {}
    for iid, it in sorted(items.items()):
        if it.status != "held":  # a held question stays in the graph for review, but no quiz serves it
            by_topic_level.setdefault((it.topic_id, it.level), []).append(iid)
    return Graph(kb, items, passages, {k: tuple(v) for k, v in by_topic_level.items()}, proposed, path, meta.get("content_hash", ""))


def with_bank(graph: Graph, counts: dict[tuple[str, int], int]) -> Graph:
    """A copy of the graph whose bank has placeholder questions: ids only, no text. For simulations,
    where an answer depends on the simulated student and not on the question."""
    by_topic_level = {key: tuple(f"synthetic:{key[0]}:L{key[1]}:{n:03d}" for n in range(count)) for key, count in sorted(counts.items()) if count > 0}
    return Graph(graph.kb, {}, {}, by_topic_level, graph.proposed, graph.path, graph.content_hash + ":synthetic")
