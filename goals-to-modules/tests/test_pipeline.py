"""End-to-end + invariant tests on a synthetic SDE-like domain served from a local HTTP server (no internet needed).
Run:  python -m unittest discover -s tests -v          (from the graph/ folder)
The LLM is replaced by canned replies in work/responses, including a deliberately INVENTED quote to prove the code rejects it.
"""
import json, os, shutil, subprocess, sys, tempfile, threading, unittest, http.server, functools
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
os.environ["NO_PROXY"] = "127.0.0.1,localhost"; os.environ["no_proxy"] = "127.0.0.1,localhost"

TOPICS = [("Variables and control flow", "Variables hold values and control flow decides which statement runs next in a program."),
          ("Functions", "Recall that variables and control flow let us write statements; a function packages those statements so they can be reused and tested."),
          ("Arrays and lists", "An array or list stores many values in order, and we index into it using loops from control flow and functions."),
          ("Hash tables", "A hash table maps keys to values. Recall that an array gives constant time indexing, and hashing turns a key into an array index."),
          ("Sorting algorithms", "Sorting algorithms rearrange an array or list so that its items are in order, using loops and comparisons between elements."),
          ("Graph algorithms", "Graph algorithms such as breadth first search use a hash table to mark visited nodes and a list as the queue of nodes still to explore.")]
SKILLS = [{"skill_id": "control_flow", "label": "Variables and control flow", "domain": "Programming", "level": 1, "description": "Variables, conditionals, loops.", "patterns": "variables|control flow"},
          {"skill_id": "functions", "label": "Functions", "domain": "Programming", "level": 1, "description": "Defining and calling functions.", "patterns": "function"},
          {"skill_id": "arrays", "label": "Arrays and lists", "domain": "Data structures", "level": 2, "description": "Ordered indexed collections.", "patterns": "array|list"},
          {"skill_id": "hashing", "label": "Hash tables", "domain": "Data structures", "level": 2, "description": "Key-value maps via hashing.", "patterns": "hash"},
          {"skill_id": "sorting", "label": "Sorting algorithms", "domain": "Algorithms", "level": 3, "description": "Ordering items.", "patterns": "sorting|sort"},
          {"skill_id": "graph_algos", "label": "Graph algorithms", "domain": "Algorithms", "level": 3, "description": "Traversal of graphs.", "patterns": "graph"}]


class Toy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        site = cls.tmp / "site"; site.mkdir()
        rows = []
        for c, cname in enumerate(["Course Alpha", "Course Beta", "Course Gamma"], 1):
            for i, (t, body) in enumerate(TOPICS, 1):
                fn = f"c{c}_{i}.html"
                (site / fn).write_text(f"<html><head><title>{t}</title></head><body><nav>menu</nav><h1>{t}</h1><p>{body} This lesson continues with worked examples and exercises for students.</p></body></html>")
                rows.append(dict(ID=f"SDE-{c:03d}-{i:02d}", Resource=cname, Type="Course", Specific_Section=t, Estimated_Minutes=30, Difficulty="Beginner",
                                 URL=f"@@/{fn}", **{"Use in system": "Ingest candidate" if not (c == 3 and i == 6) else "Link only"}))
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        h = functools.partial(Quiet, directory=str(site))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        df = pd.DataFrame(rows); df["URL"] = df.URL.str.replace("@@", f"http://127.0.0.1:{cls.port}")
        cls.dom = cls.tmp / "domains" / "toy"; (cls.dom).mkdir(parents=True)
        df.to_csv(cls.dom / "units.csv", index=False)
        (cls.dom / "domain.toml").write_text(f'''name="Toy SDE"
title="Toy SDE skill graph"
[goals]
enabled=false
[source.units]
kind="csv"
path="units.csv"
[source.units.columns]
unit_id="ID"
resource_name="Resource"
resource_type="Type"
section="Specific_Section"
minutes="Estimated_Minutes"
difficulty="Difficulty"
url="URL"
use_in_system="Use in system"
[source.units.group]
unit_id_regex='^(?P<resource>SDE-\\d{{3}})-(?P<seq>\\d{{2}})$'
[source.chunks]
kind="sqlite"
path="../../work/toy/content.db"
table="content_chunks"
[ingest]
enabled=true
use_col="use_in_system"
use_values=["Ingest candidate"]
[mapping]
max_auto_skills=2
[order]
min_units=6
[order.pages]
enabled=false
[auto_edges]
enabled=false
min_courses=3
[llm]
provider="prompt_pack"
''')
        for f in ("skills.csv", "edges.csv", "unit_skill.csv", "adjudications.csv"):
            (cls.dom / f).write_text({"skills.csv": "skill_id,label,domain,level,description,patterns,title_patterns,generic\n", "edges.csv": "prereq_skill_id,skill_id,strength,rationale\n",
                                      "unit_skill.csv": "unit_id,skill_ids,confidence\n", "adjudications.csv": "prereq_skill_id,skill_id,action,note\n"}[f])
        work = cls.tmp / "work" / "toy"; (work / "responses").mkdir(parents=True)
        (work / "responses" / "skills_batch00.txt").write_text("```json\n" + json.dumps(SKILLS + [{"skill_id": "bad", "label": "Bad", "patterns": "(unclosed"}]) + "\n```")
        edge = lambda a, b, v, q: {"pair": f"{a}>{b}", "verdict": v, "quote": q, "why": "toy"}
        (work / "responses" / "edges_batch000.txt").write_text(json.dumps([
            edge("control_flow", "functions", "must", "Recall that variables and control flow let us write statements; a function packages those statements so they can be reused and tested."),
            edge("arrays", "hashing", "must", "Recall that an array gives constant time indexing, and hashing turns a key into an array index."),
            edge("hashing", "graph_algos", "helpful", "This sentence was invented by the model and is not in the text at all."),
        ]))
        # run via the CLI, as a user would
        cls.env = {**os.environ}
        cls.cli = [sys.executable, str(ROOT / "pipeline" / "run.py")]
        shutil.copytree(ROOT / "pipeline", cls.tmp / "pipeline"); shutil.copytree(ROOT / "domains" / "_template", cls.tmp / "domains" / "_template")
        cls.cli = [sys.executable, str(cls.tmp / "pipeline" / "run.py")]
        cls.out = cls.tmp / "output" / "toy"
        r = subprocess.run(cls.cli + ["all", str(cls.dom), "--accept-proposed"], capture_output=True, text=True, env=cls.env, cwd=cls.tmp)
        cls.log = r.stdout + r.stderr; cls.rc = r.returncode

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_pipeline_ran(self): self.assertEqual(self.rc, 0, self.log)

    def test_ingest_respects_use_in_system(self):
        L = pd.read_csv(self.tmp / "work" / "toy" / "ingest_log.csv")
        self.assertEqual(int(L.chunks.gt(0).sum()), 17)                        # 18 units, 1 'Link only'
        self.assertTrue(L[L.unit_id == "SDE-003-06"].status.iloc[0].startswith("skipped"))

    def test_invalid_skill_rejected(self):
        S = pd.read_csv(self.dom / "skills.csv"); self.assertEqual(len(S), 6); self.assertNotIn("bad", set(S.skill_id))

    def test_invented_quote_rejected(self):
        P = pd.read_csv(self.tmp / "work" / "toy" / "edges_proposed.csv").fillna("")
        bad = P[(P.prereq_skill_id == "hashing") & (P.skill_id == "graph_algos")].iloc[0]
        self.assertEqual(bad.quote_grounded, 0); self.assertNotEqual(bad.quote_rejected, "")
        E = pd.read_csv(self.out / "skill_prerequisites.csv")
        self.assertNotIn(("hashing", "graph_algos"), set(zip(E.prereq_skill_id, E.skill_id)))

    def test_grounded_edges_in_graph_and_audit_passes(self):
        E = pd.read_csv(self.out / "skill_prerequisites.csv")
        self.assertEqual(set(zip(E.prereq_skill_id, E.skill_id)), {("control_flow", "functions"), ("arrays", "hashing")})
        self.assertTrue((E.order_support == 3).all())                           # all three courses teach them in this order
        self.assertIn("PASS", (self.out / "audit_report.md").read_text())

    def test_viewer_and_provenance(self):
        self.assertTrue((self.out / "skill_graph_viewer.html").stat().st_size > 5000)
        self.assertIn("skills.csv(out)", json.loads((self.out / "provenance.json").read_text()))

    def test_audit_detects_corruption(self):
        import gb_audit
        o = self.tmp / "corrupt"; shutil.copytree(self.out, o)
        E = pd.read_csv(o / "skill_prerequisites.csv")
        E.loc[0, "source_quote"] = "A sentence that is nowhere in the cited chunk of the content database."
        E = pd.concat([E, pd.DataFrame([dict(E.iloc[0].to_dict(), prereq_skill_id="functions", skill_id="control_flow", source_quote="")])], ignore_index=True)  # creates a 2-cycle
        E.to_csv(o / "skill_prerequisites.csv", index=False)
        ok, res, _ = gb_audit.audit(self.dom, o, self.tmp / "work" / "toy" / "content.db", strict=False)
        self.assertFalse(ok); failed = {n for n, k, _ in res if not k}
        self.assertTrue(any("acyclic" in n for n in failed)); self.assertTrue(any("quoted" in n for n in failed))


class Validate(unittest.TestCase):
    def test_wilson_and_kappa(self):
        import gb_validate as v
        lo, hi = v.wilson(8, 10); self.assertAlmostEqual(lo, 0.490, places=2); self.assertAlmostEqual(hi, 0.943, places=2)
        self.assertEqual(v.kappa(["must"] * 4, ["must"] * 4), 1.0)


if __name__ == "__main__":
    unittest.main()
