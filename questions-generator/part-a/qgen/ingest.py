"""Stage 0: turn the skill graph and lesson Markdown into one skill pack per skill."""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from .config import PACK_PASSAGES, PACK_PER_FILE, PASSAGE_CHARS, TRACKS, WORK, content_dir, graph_dir

CONFIDENCE = {"high": 0, "medium": 1, "low": 2}
STOPWORDS = set("""a an and are as at be by for from how in into is it of on or the to with using use
its their this that these those vs via e g i etc""".split())
HEADING = re.compile(r"^#{1,6}\s+(.*\S)")
MAX_CANDIDATE_FILES = 250


def graph(track: str) -> sqlite3.Connection:
    path = graph_dir(track) / "graph.db"
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def load_skills(track: str) -> list[dict]:
    with closing(graph(track)) as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM skills ORDER BY skill_id")]


# ---------------------------------------------------------------- passages


def strip_frontmatter(lines: list[str]) -> tuple[dict, int]:
    """Skip leading YAML blocks. Returns simple key: value pairs and the first body line index."""
    meta, index = {}, 0
    while index < len(lines) and lines[index].strip() == "---":
        end = next((i for i in range(index + 1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            break
        for line in lines[index + 1:end]:
            key, sep, value = line.partition(":")
            if sep and not line.startswith((" ", "-")):
                meta.setdefault(key.strip(), value.strip().strip('"'))
        index = end + 1
    return meta, index


def split_long(text: str, limit: int) -> list[str]:
    """Split one long block (often a transcript line) at sentence ends."""
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > limit:
            pieces.append((current + " " + sentence[:limit]).strip())
            current, sentence = "", sentence[limit:]
        if len(current) + len(sentence) + 1 > limit and current:
            pieces.append(current.strip())
            current = ""
        current += " " + sentence
    if current.strip():
        pieces.append(current.strip())
    return pieces


def split_passages(text: str, limit: int = PASSAGE_CHARS) -> list[dict]:
    """Split Markdown into passages of about `limit` characters, starting a new one at each heading."""
    lines = text.splitlines()
    _, body = strip_frontmatter(lines)
    blocks = []  # (start line, end line, text, heading or None)
    start = None
    for number in range(body, len(lines) + 1):
        line = lines[number] if number < len(lines) else ""
        heading = HEADING.match(line)
        if (not line.strip() or heading) and start is not None:
            blocks.append((start + 1, number, "\n".join(lines[start:number]), None))
            start = None
        if heading:
            blocks.append((number + 1, number + 1, line, heading[1]))
        elif line.strip() and start is None:
            start = number
    passages, current, title = [], None, ""

    def flush():
        if current and len(current["text"].strip()) >= 120:
            passages.append({**current, "text": current["text"].strip()})

    for first, last, block, heading in blocks:
        if heading is not None:
            flush()
            title = heading
            current = {"start": first, "end": last, "title": title, "text": block}
            continue
        parts = split_long(block, limit) if len(block) > limit else [block]
        for part in parts:
            heading_only = current is not None and current["end"] == current["start"] and \
                HEADING.match(current["text"]) is not None
            if current is None or (len(current["text"]) + len(part) + 2 > limit and not heading_only):
                flush()
                current = {"start": first, "end": last, "title": title, "text": part}
            else:
                current["text"] += "\n\n" + part
                current["end"] = last
    flush()
    return passages


def build_index(index_path: Path, tracks=TRACKS) -> sqlite3.Connection:
    """Index the lesson files of every track. Tracks already in the index are kept; new ones are added."""
    index_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(index_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, track TEXT, path TEXT, title TEXT, url TEXT,
                                         licence TEXT, UNIQUE(track, path));
        CREATE TABLE IF NOT EXISTS passages(id INTEGER PRIMARY KEY, file_id INTEGER, start INTEGER, end INTEGER,
                                            title TEXT, text TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(text, content='passages', content_rowid='id',
                                                                   tokenize='porter unicode61');
    """)
    indexed = {row[0] for row in conn.execute("SELECT DISTINCT track FROM files")}
    missing = [t for t in tracks if t not in indexed]
    if not missing:
        return conn
    with conn:
        for track in missing:
            root = content_dir(track)
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*.md")):
                text = path.read_text(encoding="utf-8", errors="replace")
                meta, _ = strip_frontmatter(text.splitlines())
                cur = conn.execute(
                    "INSERT INTO files(track, path, title, url, licence) VALUES (?,?,?,?,?)",
                    (track, path.relative_to(root).as_posix(), meta.get("title"), meta.get("url"),
                     meta.get("licence")),
                )
                conn.executemany(
                    "INSERT INTO passages(file_id, start, end, title, text) VALUES (?,?,?,?,?)",
                    [(cur.lastrowid, p["start"], p["end"], p["title"], p["text"])
                     for p in split_passages(text)],
                )
        conn.execute("INSERT INTO passages_fts(passages_fts) VALUES ('rebuild')")
    return conn


# ---------------------------------------------------------------- skill packs


def disk_paths(index: sqlite3.Connection, track: str) -> dict[str, int]:
    return {path.casefold(): file_id for file_id, path in
            index.execute("SELECT id, path FROM files WHERE track = ?", (track,))}


def resolve(paths: dict[str, int], name: str) -> int | None:
    for candidate in (name, name + ".md", name + ".md.md"):
        if candidate.casefold() in paths:
            return paths[candidate.casefold()]
    return None


def candidate_files(conn: sqlite3.Connection, paths: dict[str, int], skill_id: str) -> list[tuple[int, str, dict]]:
    """Files that teach the skill, best unit first: (file id, unit id, unit_content row)."""
    units = conn.execute(
        "SELECT unit_id, is_primary, confidence, content_words FROM resource_skill_map WHERE skill_id = ?",
        (skill_id,),
    ).fetchall()
    units.sort(key=lambda u: (-(u["is_primary"] or 0), CONFIDENCE.get(u["confidence"], 3),
                              -(u["content_words"] or 0), u["unit_id"]))
    relevant_pages = {row[0] for row in conn.execute(
        "SELECT page_url FROM page_skill_map WHERE skill_id = ? AND score >= 3", (skill_id,))}
    owned_files, linked_files = [], []
    for unit in units:
        unit_id = unit["unit_id"]
        # A lesson unit (SDE-065-26) owns SDE-065/SDE-065-26/…; a whole-resource unit (AIML-024)
        # owns AIML-024/AIML-024-… files. Other linked pages count only if the page map ties them
        # to this skill.
        source = unit_id.rsplit("-", 1)[0] if unit_id.count("-") == 2 else unit_id
        own = re.compile(rf"{re.escape(source)}/{re.escape(unit_id)}(?![0-9])", re.IGNORECASE)
        rows = conn.execute(
            "SELECT file, scope, page_url, page_title, licence FROM unit_content WHERE unit_id = ?", (unit_id,)
        ).fetchall()
        for row in rows:
            if row["scope"] == "unit id" or own.match(row["file"]):
                owned_files.append((unit_id, row))
            elif row["page_url"] in relevant_pages:
                linked_files.append((unit_id, row))
    # Owned files first, so each file is credited to the unit it belongs to.
    seen, files = set(), []
    for unit_id, row in owned_files + linked_files:
        file_id = resolve(paths, row["file"])
        if file_id is None or file_id in seen:
            continue
        seen.add(file_id)
        files.append((file_id, unit_id, dict(row)))
        if len(files) >= MAX_CANDIDATE_FILES:
            break
    return files


def fts_query(*texts: str) -> str:
    words = {w for t in texts for w in re.findall(r"[a-z][a-z0-9]+", (t or "").casefold())}
    words = sorted(w for w in words - STOPWORDS if len(w) > 2)
    return " OR ".join(f'"{w}"' for w in words)


def rank_passages(index: sqlite3.Connection, files: list, skill: dict) -> list[dict]:
    if not files:
        return []
    unit_of = {file_id: (unit, row) for file_id, unit, row in files}
    rank_of = {file_id: rank for rank, (file_id, _, _) in enumerate(files)}
    index.execute("CREATE TEMP TABLE IF NOT EXISTS cand(file_id INTEGER PRIMARY KEY)")
    index.execute("DELETE FROM cand")
    index.executemany("INSERT INTO cand VALUES (?)", [(f,) for f in unit_of])
    query = fts_query(skill["label"], skill["description"], skill["skill_id"].replace("_", " "))
    rows = index.execute(
        """SELECT p.id, p.file_id, p.start, p.end, p.title, p.text, f.path, f.title, f.url, f.licence
           FROM passages_fts JOIN passages p ON p.id = passages_fts.rowid
           JOIN files f ON f.id = p.file_id JOIN cand c ON c.file_id = p.file_id
           WHERE passages_fts MATCH ? ORDER BY bm25(passages_fts) LIMIT 400""",
        (query,),
    ).fetchall() if query else []
    if not rows:  # fall back to the opening passages of the best-ranked files
        rows = index.execute(
            """SELECT p.id, p.file_id, p.start, p.end, p.title, p.text, f.path, f.title, f.url, f.licence
               FROM passages p JOIN files f ON f.id = p.file_id JOIN cand c ON c.file_id = p.file_id
               ORDER BY p.id"""
        ).fetchall()
        rows.sort(key=lambda r: rank_of[r[1]])
    chosen, per_file = [], {}
    for _, file_id, start, end, heading, text, path, title, url, licence in rows:
        unit, meta = unit_of[file_id]
        if per_file.get(file_id, 0) >= PACK_PER_FILE:
            continue
        per_file[file_id] = per_file.get(file_id, 0) + 1
        chosen.append({
            "unit": unit, "file": path, "start": start, "end": end, "heading": heading,
            "title": title or meta["page_title"] or heading, "url": url or meta["page_url"],
            "licence": licence or meta["licence"], "text": text,
        })
        if len(chosen) == PACK_PASSAGES:
            break
    for number, passage in enumerate(chosen, 1):
        passage["id"] = f"P{number}"
    return chosen


def prerequisites(conn: sqlite3.Connection, skill_id: str) -> list[dict]:
    return [dict(row) for row in conn.execute(
        """SELECT s.skill_id, s.label FROM skill_prerequisites p JOIN skills s ON s.skill_id = p.prereq_skill_id
           WHERE p.skill_id = ? AND p.strength = 'hard' AND COALESCE(p.needs_review, 0) = 0
           ORDER BY s.skill_id""",
        (skill_id,),
    )]


def build_packs(work: Path = WORK, tracks=TRACKS, skills: set[str] | None = None, log=print) -> list[dict]:
    """Write .qgen/packs/<track>/<skill>.json and return the packs."""
    index = build_index(work / "passages.sqlite3", tracks)
    packs = []
    with closing(index):
        for track in tracks:
            paths = disk_paths(index, track)
            with closing(graph(track)) as conn:
                for skill in conn.execute("SELECT * FROM skills ORDER BY skill_id").fetchall():
                    skill = dict(skill)
                    if skills and skill["skill_id"] not in skills:
                        continue
                    files = candidate_files(conn, paths, skill["skill_id"])
                    passages = rank_passages(index, files, skill)
                    pack = {
                        "track": track, "skill_id": skill["skill_id"], "label": skill["label"],
                        "description": skill["description"], "domain": skill["domain"],
                        "graph_level": skill["level"],
                        "prerequisites": prerequisites(conn, skill["skill_id"]),
                        "grounding": "sources" if passages else "description_only",
                        "passages": passages,
                    }
                    path = work / "packs" / track / f"{skill['skill_id']}.json"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
                    packs.append(pack)
    no_text = [f"{p['track']}/{p['skill_id']}" for p in packs if p["grounding"] == "description_only"]
    log(f"Built {len(packs)} skill packs; {len(no_text)} have no indexed text")
    for name in no_text:
        log(f"  description only: {name}")
    return packs


def load_pack(work: Path, track: str, skill_id: str) -> dict:
    return json.loads((work / "packs" / track / f"{skill_id}.json").read_text(encoding="utf-8"))
