"""Stage 1 - INGEST: sheet of units (with URLs)  ->  content database (content_chunks + FTS).

Rules (all configurable in domain.toml [ingest]):
  * only rows whose `use_col` value is in `use_values` are fetched (default: 'Ingest candidate');
    'Link only' rows are never downloaded - they stay links in the viewer.
  * optional licence filter (`licence_col` in `licence_ok`).
  * every fetch is cached on disk (cache/<sha1>) and logged to ingest_log.csv (status, bytes, words, reason).
  * html / markdown / ipynb / txt / pdf (pypdf if installed) are turned into heading-aware chunks.
  * same table layout as the existing staging DB, so the later stages do not care where text came from.
Standard library only (pypdf optional). Run on a machine with internet access.
"""
import csv, hashlib, io, json, re, sqlite3, sys, time, urllib.request, urllib.error
from html.parser import HTMLParser
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS content_chunks(
  chunk_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, page_url TEXT NOT NULL, page_title TEXT,
  heading TEXT, text TEXT, words INTEGER, licence TEXT);
CREATE INDEX IF NOT EXISTS idx_chunks_source ON content_chunks(source_id);
CREATE VIRTUAL TABLE IF NOT EXISTS content_fts USING fts5(chunk_id UNINDEXED, heading, text);
"""
UA = "Mozilla/5.0 (compatible; skillgraph-ingest/1.0; educational research)"
SKIP_HOSTS = ("youtube.com", "youtu.be")      # transcripts need a licence decision; handled by a separate source


class _Text(HTMLParser):
    BLOCK = {"p", "div", "li", "br", "tr", "section", "article", "pre", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}
    DROP = {"script", "style", "nav", "footer", "header", "aside", "noscript", "form", "svg"}

    def __init__(self):
        super().__init__(); self.out = []; self.skip = 0; self.title = ""; self._t = False; self._h = None

    def handle_starttag(self, t, a):
        if t in self.DROP: self.skip += 1
        if t == "title": self._t = True
        if t in ("h1", "h2", "h3", "h4"): self.out.append(("\n#H%s " % t[1], True)); self._h = t
        elif t in self.BLOCK: self.out.append(("\n", False))

    def handle_endtag(self, t):
        if t in self.DROP and self.skip: self.skip -= 1
        if t == "title": self._t = False
        if t in ("h1", "h2", "h3", "h4"): self.out.append(("\n", False))

    def handle_data(self, d):
        if self._t: self.title += d
        elif not self.skip and d.strip(): self.out.append((d, False))


def html_to_md(html):
    p = _Text(); p.feed(html)
    return re.sub(r"\n{3,}", "\n\n", "".join(x for x, _ in p.out)), p.title.strip()


def ipynb_to_md(raw):
    nb = json.loads(raw); out = []
    for c in nb.get("cells", []):
        s = "".join(c.get("source", []))
        if c.get("cell_type") == "markdown":
            out.append(re.sub(r"^(#{1,4}) ", lambda m: "\n#H%d " % len(m.group(1)), s, flags=re.M))
    return "\n\n".join(out)


def pdf_to_md(raw):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("pypdf not installed (pip install pypdf)")
    return "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)


def md_normal(s):
    return re.sub(r"^(#{1,4}) ", lambda m: "#H%d " % len(m.group(1)), s, flags=re.M)


def chunk(text, target=220, hard=380):
    """split on headings, then on paragraphs up to ~target words. returns [(heading_path, text)]"""
    chunks, path, buf, n = [], [], [], 0

    def flush():
        nonlocal buf, n
        t = " ".join(buf).strip()
        if len(t.split()) >= 12: chunks.append((" > ".join(path), t))
        buf, n = [], 0
    for para in re.split(r"\n\s*\n|\n(?=#H)", text):
        para = para.strip()
        if not para: continue
        m = re.match(r"#H(\d) (.*)", para, flags=re.S)
        if m:
            flush(); lvl = int(m.group(1)); head = m.group(2).split("\n")[0].strip()[:120]
            path[:] = path[:lvl - 1] + [head]
            para = m.group(2)[len(head):].strip()
            if not para: continue
        w = len(para.split())
        if n and n + w > target: flush()
        buf.append(para); n += w
        if n >= hard: flush()
    flush()
    return chunks


def fetch(url, cache, timeout=25, retries=2, pause=0.6):
    h = hashlib.sha1(url.encode()).hexdigest()
    f = cache / h
    if f.exists(): return f.read_bytes(), "cached"
    err = ""
    for i in range(retries + 1):
        try:
            rq = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(rq, timeout=timeout) as r:
                raw = r.read(8_000_000); f.write_bytes(raw); time.sleep(pause)
                return raw, "ok"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            err = str(e)[:80]; time.sleep(1.5 * (i + 1))
    return None, "failed: " + err


def run(units, cfg, out_db, work):
    """units: DataFrame with canonical columns (unit_id, resource_id, url, ...) plus raw sheet columns kept by read_table."""
    ic = cfg.get("ingest", {})
    use_col, use_vals = ic.get("use_col", "use_in_system"), set(ic.get("use_values", ["Ingest candidate"]))
    lic_col, lic_ok = ic.get("licence_col", ""), set(ic.get("licence_ok", []))
    skip_hosts = tuple(ic.get("skip_hosts", SKIP_HOSTS))
    cache = Path(work) / "cache"; cache.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out_db); db.executescript(SCHEMA)
    log, seen = [], set()
    for _, u in units.iterrows():
        url = str(u.get("url", "") or "").strip(); uid = str(u["unit_id"]); rid = str(u.get("resource_id") or uid)
        rec = {"unit_id": uid, "url": url, "status": "", "words": 0, "chunks": 0}
        if use_col in units.columns and str(u[use_col]).strip() not in use_vals: rec["status"] = "skipped: use_in_system=" + str(u[use_col]); log.append(rec); continue
        if lic_col and lic_ok and str(u.get(lic_col, "")).strip() not in lic_ok: rec["status"] = "skipped: licence=" + str(u.get(lic_col)); log.append(rec); continue
        if not url.startswith("http"): rec["status"] = "skipped: no url"; log.append(rec); continue
        if any(h in url for h in skip_hosts): rec["status"] = "skipped: host needs transcript source"; log.append(rec); continue
        if url in seen: rec["status"] = "skipped: same url as earlier unit"; log.append(rec); continue
        seen.add(url)
        raw, st = fetch(url, cache)
        if raw is None: rec["status"] = st; log.append(rec); continue
        try:
            low = url.lower().split("?")[0]
            if low.endswith(".pdf") or raw[:4] == b"%PDF": md, title = pdf_to_md(raw), ""
            elif low.endswith(".ipynb"): md, title = ipynb_to_md(raw.decode("utf8", "ignore")), ""
            elif low.endswith((".md", ".txt", ".rst")): md, title = md_normal(raw.decode("utf8", "ignore")), ""
            else: md, title = html_to_md(raw.decode("utf8", "ignore")); md = md_normal(md)
        except Exception as e:
            rec["status"] = "parse failed: " + str(e)[:80]; log.append(rec); continue
        title = title or str(u.get("section") or u.get("resource_name") or uid)
        lic = str(u.get(lic_col, "")) if lic_col else ""
        ch = chunk(md)
        for i, (hd, tx) in enumerate(ch):
            db.execute("INSERT OR REPLACE INTO content_chunks VALUES(?,?,?,?,?,?,?,?)",
                       ("%s/%s#%d" % (rid, uid, i), rid, url, title, hd, tx, len(tx.split()), lic))
            db.execute("INSERT INTO content_fts(chunk_id,heading,text) VALUES(?,?,?)", ("%s/%s#%d" % (rid, uid, i), hd, tx))
        rec.update(status=st + (" (no text found)" if not ch else ""), words=sum(len(t.split()) for _, t in ch), chunks=len(ch)); log.append(rec)
    db.commit(); db.close()
    lp = Path(work) / "ingest_log.csv"
    with open(lp, "w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=["unit_id", "url", "status", "chunks", "words"]); w.writeheader(); w.writerows(log)
    ok = sum(1 for r in log if r["chunks"]); print("ingest: %d units, %d with text, %d skipped/failed -> %s (log %s)" % (len(log), ok, len(log) - ok, out_db, lp))
    return lp


def run_folder(units, cfg, out_db, work):
    """Folder mode: <folder>/<resource folder>/**/*.md  ->  content.db.  The resource folder name is the source_id and should equal the
    resource id used in the sheet (e.g. SDE-012). A file named after a unit id (SDE-012-05.md) is linked to that unit. Optional YAML front
    matter may give `url:` and `title:`."""
    ic = cfg.get("ingest", {}); root = (Path(cfg["_dir"]) / ic["folder"]).resolve()
    if not root.is_dir(): raise SystemExit(f"[ingest] folder {root} not found")
    exts = tuple(ic.get("extensions", [".md", ".markdown", ".txt"]))
    skip = re.compile(ic.get("exclude_regex", r"provenance|ledger|^readme|changelog|license"), re.I)   # not course content
    rid_of = {}
    for _, u in units.iterrows():
        if u.get("resource_id"): rid_of[str(u["unit_id"])] = str(u["resource_id"])
    url_of = {str(u["unit_id"]): str(u.get("url") or "") for _, u in units.iterrows()}
    known = set(rid_of.values())
    rx = cfg.get("source", {}).get("units", {}).get("group", {}).get("unit_id_regex")
    for uid in units.unit_id.astype(str):                       # resource id = regex group "resource" of the unit id, as in the build
        m = re.match(rx, uid) if rx else None
        known.add(m.group("resource") if m and "resource" in m.groupdict() else uid)
    db = sqlite3.connect(out_db); db.executescript(SCHEMA); log = []
    for f in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts):
        rel = f.relative_to(root); parts = rel.parts
        stem = re.sub(r"\.(md|markdown|txt)$", "", f.stem, flags=re.I)      # 'x.md.md' -> 'x'
        if skip.search(stem): log.append(dict(unit_id=stem, url=str(rel), status="skipped: excluded by exclude_regex", chunks=0, words=0)); continue
        src = parts[0] if len(parts) > 1 else re.sub(r"\.(md|markdown|txt)$", "", f.stem, flags=re.I)
        raw = f.read_text(encoding="utf8", errors="ignore"); meta = {}
        m = re.match(r"^---\n(.*?)\n---\n", raw, flags=re.S)
        if m:
            for ln in m.group(1).splitlines():
                if ":" in ln: k, v = ln.split(":", 1); meta[k.strip().lower()] = v.strip().strip("\"'")
            raw = raw[m.end():]
        h1 = re.search(r"^#\s+(.+)$", raw, flags=re.M)
        title = meta.get("title") or (h1.group(1).strip() if h1 else stem)
        url = meta.get("url") or url_of.get(stem) or ("file://" + str(rel))
        ch = chunk(md_normal(raw)); fid = "/".join(parts[:-1] + (stem,)) if len(parts) > 1 else f"{src}/{stem}"
        for i, (hd, tx) in enumerate(ch):
            cid = f"{fid}#{i}"
            db.execute("INSERT OR REPLACE INTO content_chunks VALUES(?,?,?,?,?,?,?,?)", (cid, src, url, title, hd, tx, len(tx.split()), meta.get("licence", "")))
            db.execute("INSERT INTO content_fts(chunk_id,heading,text) VALUES(?,?,?)", (cid, hd, tx))
        log.append(dict(unit_id=stem, url=str(rel), status="ok" if ch else "no text", chunks=len(ch), words=sum(len(t.split()) for _, t in ch)))
    db.commit(); db.close()
    with open(Path(work) / "ingest_log.csv", "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, fieldnames=["unit_id", "url", "status", "chunks", "words"]); w.writeheader(); w.writerows(log)
    srcs = {r.split("/")[0] for r in [x["url"] for x in log]}
    miss = sorted(s for s in srcs if known and s not in known)
    print(f"folder ingest: {len(log)} files, {sum(1 for r in log if r['chunks'])} with text -> {out_db}")
    if miss: print(f"WARNING: folders not matching any resource id in the sheet (rename them to the sheet's resource id): {miss[:10]}")
