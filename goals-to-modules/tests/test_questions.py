import sys, unittest, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import gb_questions as Q

QC = Q.cfgq({})
TXT = "A mutex is a lock that lets only one thread enter a critical section at a time. Threads that fail to acquire it must wait until the owner releases it."
SLOT = dict(slot="s-q01", skill_id="s", type="mcq", level="recall", difficulty="easy", chunk_id="f#0", unit_id="u", text=TXT)
GOOD = dict(slot="s-q01", type="mcq", question="Which primitive allows only one thread into a critical section at a time?",
            options=["Mutex", "Barrier", "Pipe", "Socket"], answer="A", rationale="r",
            support_quote="A mutex is a lock that lets only one thread enter a critical section at a time.")


class T(unittest.TestCase):
    def v(self, q, slot=SLOT): return Q.validate(q, slot, QC)

    def test_good_passes(self):
        bad, flags, _ = self.v(GOOD); self.assertEqual(bad, [])

    def test_invented_quote_rejected(self):
        bad, _, _ = self.v({**GOOD, "support_quote": "A mutex is always faster than a semaphore."}); self.assertTrue(any("verbatim" in b for b in bad))

    def test_mcq_rules(self):
        self.assertTrue(any("duplicate" in b for b in self.v({**GOOD, "options": ["Mutex", "mutex", "Pipe", "Socket"]})[0]))
        self.assertTrue(any("above" in b for b in self.v({**GOOD, "options": ["Mutex", "Barrier", "Pipe", "None of the above"]})[0]))
        self.assertTrue(any("letter" in b for b in self.v({**GOOD, "answer": "E"})[0]))
        self.assertTrue(any("refers" in b for b in self.v({**GOOD, "question": "According to the text, which primitive allows one thread in?"})[0]))
        self.assertTrue(any("appears in the question" in b for b in self.v({**GOOD, "question": "Is a Mutex the primitive that allows one thread in at a time?"})[0]))

    def test_code_trace_is_executed(self):
        s = {**SLOT, "type": "code_trace", "level": "apply"}
        q = dict(type="code_trace", question="What does this print?", code="x = [1, 2, 3]\nprint(sum(x))", answer="6", language="python", support_quote=GOOD["support_quote"])
        bad, _, ver = self.v(q, s); self.assertEqual((bad, ver), ([], 1))
        bad, _, _ = self.v({**q, "answer": "7"}, s); self.assertTrue(any("does not match" in b for b in bad))
        _, flags, ver = self.v({**q, "code": "import os\nprint(1)", "answer": "1"}, s); self.assertEqual(ver, 0); self.assertTrue(flags)

    def test_fill_blank(self):
        s = {**SLOT, "type": "fill_blank"}
        q = dict(type="fill_blank", question="A _____ lets only one thread enter a critical section.", answer=["mutex"], support_quote=GOOD["support_quote"])
        self.assertEqual(self.v(q, s)[0], [])
        self.assertTrue(self.v({**q, "question": "A lets only one thread enter a critical section."}, s)[0])

    def test_option_prefix_and_blank_and_match(self):
        q = {**GOOD, "options": ["A) Mutex", "B) Barrier", "C) Pipe", "D) Socket"]}
        self.assertEqual(self.v(q)[0], []); self.assertEqual(q["options"][0], "Mutex")
        s = {**SLOT, "type": "fill_blank"}
        fb = dict(type="fill_blank", question="A ____ lets only one thread enter a critical section.", answer=["mutex"], support_quote=GOOD["support_quote"])
        self.assertEqual(self.v(fb, s)[0], [])
        self.assertTrue(Q._same("default_rng()", ["np.random.default_rng", "default_rng"], "short_answer"))
        self.assertTrue(Q._same("the median of the target values", ["median"], "short_answer"))
        self.assertFalse(Q._same("mean", ["median"], "short_answer"))

    def test_clean_drops_boilerplate(self):
        c = Q.clean("A mutex is a lock.\n\nYour browser does not support some features required to play this video.\n\nStrang, G. ISBN: 9780980232776.")
        self.assertEqual(c, "A mutex is a lock.")

    def test_plan_and_dedup(self):
        self.assertEqual(Q.plan_n(0, 0, QC), 0)
        self.assertEqual(Q.plan_n(100000, 50, QC), 12)
        self.assertEqual(Q.plan_n(400, 2, QC), 3)                       # at least min, never more than 2 per chunk
        rows = [dict(skill_id="s", question="Which primitive allows only one thread into a critical section?", reject_reason=""),
                dict(skill_id="s", question="Which primitive allows only one thread into a critical section at once?", reject_reason=""),
                dict(skill_id="s", question="What does a barrier do when threads reach it?", reject_reason="")]
        Q.dedup(rows, 0.8); self.assertTrue(rows[1]["reject_reason"]); self.assertFalse(rows[2]["reject_reason"])

    def test_generate_check_finalize_with_fake_llm(self):
        class Fake:
            model = "fake"; provider = "fake"
            def ask(self, key, system, user, model=None):
                if key.startswith("q_batch"): return json.dumps([GOOD])
                return json.dumps([{"id": "s-q01", "answer": "A"}])
        SK = {"s": dict(label="Mutexes", desc="locks", generic=False)}
        rows, pend = Q.generate([SLOT], SK, Fake(), {}); self.assertEqual(pend, 0)
        Q.check(rows, {"f#0": TXT}, Fake()); Q.finalize(rows); self.assertEqual(rows[0]["status"], "ready")
        class Wrong(Fake):
            def ask(self, key, system, user, model=None): return json.dumps([{"id": "s-q01", "answer": "B"}]) if key.startswith("qcheck") else super().ask(key, system, user)
        rows, _ = Q.generate([SLOT], SK, Wrong(), {}); Q.check(rows, {"f#0": TXT}, Wrong()); Q.finalize(rows); self.assertEqual(rows[0]["status"], "needs_review")


WRITTEN = dict(type="explain", question="A teammate says a lock makes a program faster. Explain in a few sentences what a mutex does and what it costs.",
    support_quote=GOOD["support_quote"], rationale="A mutex serialises access so only one thread runs the critical section at a time.",
    criteria=[dict(id="purpose", rubric="Explain what a mutex is for.", checks=[
                  dict(id="exclusive", earns="Says only one thread at a time may enter the critical section.", not_enough="Says it 'protects data' without saying how."),
                  dict(id="waiting", earns="Says other threads must wait until the owner releases it.", not_enough="Says threads 'cooperate'.")]),
              dict(id="cost", rubric="State a cost or limit of locking.", checks=[
                  dict(id="serial", earns="Says waiting serialises work so parallel speed-up drops.", not_enough="Says locks are 'slow' with no reason."),
                  dict(id="example", earns="Names a concrete consequence such as contention or deadlock.", not_enough="Says 'it can cause problems'.")])],
    examples=[dict(label="strong", answer="A mutex lets only one thread into a critical section at a time and others wait for release. That waiting serialises the work, and contention or deadlock can follow.", found=["purpose.exclusive", "purpose.waiting", "cost.serial", "cost.example"]),
              dict(label="middle", answer="A mutex lets only one thread enter the critical section at a time. It protects the data.", found=["purpose.exclusive"]),
              dict(label="weak", answer="It is a kind of lock that is slow and can cause problems for programs.", found=[])])


class W(unittest.TestCase):
    def v(self, q): return Q.validate(q, {**SLOT, "type": "explain", "level": "understand"}, QC)

    def test_written_valid_and_each_failure(self):
        self.assertEqual(self.v(dict(WRITTEN))[0], [])
        import copy
        for mut, frag in [(lambda q: q["examples"][0].update(found=["purpose.exclusive"]), "strong"),
                          (lambda q: q["examples"][2].update(found=["purpose.exclusive"]), "weak"),
                          (lambda q: q["examples"][1].update(found=["purpose.exclusive", "purpose.waiting", "cost.serial", "cost.example"]), "middle"),
                          (lambda q: q["examples"][1].update(found=["nope.x"]), "does not exist"),
                          (lambda q: q["criteria"][0]["checks"].pop(), "exactly 2 checks"),
                          (lambda q: q["criteria"].pop(), "2-3 criteria")]:
            q = copy.deepcopy(WRITTEN); mut(q); bad = self.v(q)[0]; self.assertTrue(any(frag in b for b in bad), (frag, bad))

    def test_mcq_needs_exactly_four(self):
        self.assertTrue(any("needs 4" in b for b in Q.validate({**GOOD, "options": ["Mutex", "Barrier", "Pipe"]}, SLOT, QC)[0]))

    def test_check_written_and_export(self):
        import tempfile, json, os
        rows = [Q.to_row(WRITTEN, {**SLOT, "slot": "s-q02", "type": "explain", "level": "understand", "ref_title": "T", "ref_url": "https://x.org/a"}, [], [], 0, "fake")]
        class Fake:
            model = provider = "fake"; check_model = ""
            def ask(self, key, system, user, model=None):
                order = None
                import re
                ans = dict(re.findall(r"^(X\d): (.*)$", user, re.M))
                F = {k: {"strong": ["purpose.exclusive", "purpose.waiting", "cost.serial", "cost.example"], "middle": ["purpose.exclusive"], "weak": []}[
                        "strong" if "contention" in v else "middle" if "protects the data" in v else "weak"] for k, v in ans.items()}
                return json.dumps([{"id": "s-q02", "found": F}])
        Q.check_written(rows, Fake()); Q.finalize(rows); self.assertEqual((rows[0]["check_agree"], rows[0]["status"]), (1, "ready"))
        mc = Q.to_row(GOOD, SLOT, [], [], 0, "fake"); mc["status"] = "ready"; mc["ref_url"] = "https://x.org/a"; mc["ref_title"] = "T"
        import pandas as pd
        with tempfile.TemporaryDirectory() as td:
            td = __import__("pathlib").Path(td); (td / "d").mkdir(); (td / "out").mkdir()
            P = pd.DataFrame([mc, rows[0]]); P.to_csv(td / "q.csv", index=False)
            import gb
            orig_cfg, orig_sk = gb.load_config, gb.load_skills
            gb.load_config = lambda d: {"_dir": td / "d"}; gb.load_skills = lambda d: {}
            try: M = Q.export("x", td, str(td / "out"), None, str(td / "q.csv"))
            finally: gb.load_config, gb.load_skills = orig_cfg, orig_sk
            self.assertEqual(sorted(M.kind), ["manual", "mcq"])
            try:
                import yaml
            except ImportError: return
            mq = yaml.safe_load((td / "out/questions/mcq" / M[M.kind == "mcq"].id.iloc[0] / "question.yaml").read_text())
            self.assertEqual([o["id"] for o in mq["options"]], list("ABCD")); self.assertEqual(mq["software"], "mcq")
            ans = yaml.safe_load((td / "out/questions/mcq" / mq["id"] / "answer.yaml").read_text())
            self.assertEqual(next(o["text"] for o in mq["options"] if o["id"] == ans["correct_option_id"]), "Mutex")
            st = (td / "out/questions/mcq" / mq["id"] / "statement.md").read_text(); self.assertIn("- **A** — ", st); self.assertTrue(st.startswith("# "))
            mk = yaml.safe_load((td / "out/questions/manual" / M[M.kind == "manual"].id.iloc[0] / "marking.yaml").read_text())
            self.assertEqual(mk["status"], "draft"); self.assertEqual(len(mk["criteria"][0]["checks"]), 2); self.assertEqual([e["label"] for e in mk["examples"]], ["strong", "middle", "weak"])
            mst = (td / "out/questions/manual" / M[M.kind == "manual"].id.iloc[0] / "statement.md").read_text(); self.assertIn("## Reviewer rubric", mst)



class L(unittest.TestCase):
    def test_llm_passes_endpoint_and_extra_body(self):
        import types, tempfile, pathlib
        calls = []
        fake = types.ModuleType("litellm")
        fake.completion = lambda **kw: (calls.append(kw), types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="[]"))]))[1]
        sys.modules["litellm"] = fake
        try:
            import gb_llm
            with tempfile.TemporaryDirectory() as td:
                llm = gb_llm.LLM({"llm": {"provider": "litellm", "model": "openai/w", "check_model": "openai/c", "api_base": "https://a/v1",
                                          "check_api_base": "https://b/v1", "extra_body": {"reasoning_effort": "none"}, "check_extra_body": {}}}, pathlib.Path(td))
                llm.ask("k1", "s", "u"); llm.ask("k2", "s", "u", model="openai/c")
            self.assertEqual((calls[0]["api_base"], calls[0]["extra_body"], calls[0]["model"]), ("https://a/v1", {"reasoning_effort": "none"}, "openai/w"))
            self.assertEqual((calls[1]["api_base"], calls[1]["model"]), ("https://b/v1", "openai/c")); self.assertNotIn("extra_body", calls[1])
        finally: del sys.modules["litellm"]


class C(unittest.TestCase):
    def test_stale_reply_is_not_reused(self):
        import tempfile, pathlib, gb_llm
        with tempfile.TemporaryDirectory() as td:
            llm = gb_llm.LLM({"llm": {"provider": "prompt_pack"}}, pathlib.Path(td))
            self.assertIsNone(llm.ask("k", "s", "question one"))                 # writes the prompt, no reply yet
            (pathlib.Path(td) / "responses" / "k.txt").write_text("[1]")
            self.assertEqual(llm.ask("k", "s", "question one"), "[1]")           # same prompt -> reply reused
            self.assertIsNone(llm.ask("k", "s", "question TWO"))                 # prompt changed -> old reply dropped
            self.assertTrue((pathlib.Path(td) / "responses" / "_stale" / "k.txt").exists())


class J(unittest.TestCase):
    def test_unusable_reply_is_reported_and_discarded(self):
        class Bad:
            model = provider = "x"; gone = []
            def ask(self, key, system, user, model=None): return "Sure! Here are the questions: [{\"slot\": "     # cut off, not valid JSON
            def discard(self, key): self.gone.append(key)
        b = Bad(); SK = {"s": dict(label="M", desc="d", generic=False)}
        rows, pend = Q.generate([SLOT], SK, b, {}); self.assertEqual((rows, pend, b.gone), ([], 1, ["q_batch000"]))


class K(unittest.TestCase):
    def test_quote_matching_tolerates_look_alikes(self):
        src = "the sub-estimators are trained to predict (negative) *gradients*, which are continuous. f(x) = \\frac{1}{1 + e^{-x}}"
        self.assertTrue(Q.quote_in("the sub\u2011estimators are trained to predict (negative) gradients, which are continuous", src))
        self.assertTrue(Q.quote_in("f(x) = \x0crac{1}{1 + e^{-x}}", src))
        self.assertFalse(Q.quote_in("the sub-estimators are trained to predict labels, which are discrete", src))
        self.assertFalse(Q.quote_in("log_loss", "log_loss is a metric"))   # too short to prove anything


if __name__ == "__main__": unittest.main()
