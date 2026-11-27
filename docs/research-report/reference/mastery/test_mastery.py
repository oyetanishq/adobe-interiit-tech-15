"""Property / unit tests for the mastery model. Run: python3 test_mastery.py"""
import hashlib
import json
import random
import mastery as M

E = M.Evidence


def digest(out):
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()


def mk(n_ok, n_bad, node="k", src="quiz_item", ts=0.0, **kw):
    return [E(f"{node}-{src}-{ts}-{i}", ts, src, node, score=1.0 if i < n_ok else 0.0, **kw) for i in range(n_ok + n_bad)]


def test_determinism_and_order_invariance():
    rng = random.Random(0)
    led = mk(6, 3) + mk(2, 1, src="timed_item", ts=3.0) + [E("g", 1.0, "course_grade", "k", score=0.75)]
    ref = digest(M.mastery(led, 10.0))
    for _ in range(10):
        shuffled = led[:]
        rng.shuffle(shuffled)
        assert digest(M.mastery(shuffled, 10.0)) == ref


def test_monotone_in_evidence():
    base = mk(3, 2)
    r0 = M.mastery(base, 0.0)["k"]
    up = M.mastery(base + [E("x", 0.0, "quiz_item", "k", score=1.0)], 0.0)["k"]
    down = M.mastery(base + [E("x", 0.0, "quiz_item", "k", score=0.0)], 0.0)["k"]
    assert up["estimate"] > r0["estimate"] > down["estimate"]
    assert up["proven"] > r0["proven"] > down["proven"]


def test_claims_and_grades_never_prove():
    led = [E("s", 0, "self_declared", "k", score=0.85)] + [E(f"g{i}", 0, "course_grade", "k", score=0.95) for i in range(5)]
    r = M.mastery(led, 0.0)["k"]
    assert r["tested_mass"] == 0 and not r["demonstrated"] and r["status"] == "COMPLETED_UNVERIFIED"
    assert abs(r["proven"] - M.lower_bound(M.PRIOR_A, M.PRIOR_B, M.Z_BAND)) < 1e-12
    assert r["estimate"] < 0.80                                   # grade mass is capped at 4.0


def test_caps():
    one = M.mastery([E("s1", 0, "self_declared", "k", score=0.85)], 0.0)["k"]
    many = M.mastery([E(f"s{i}", 0, "self_declared", "k", score=0.85) for i in range(20)], 0.0)["k"]
    assert abs(one["estimate"] - many["estimate"]) < 1e-12        # repeating a claim adds nothing


def test_rapid_guess_ignored():
    base = mk(2, 2)
    fast = [E(f"r{i}", 0.0, "quiz_item", "k", score=1.0, n_options=4, rt=2.0, expected_rt=60.0) for i in range(8)]
    assert digest(M.mastery(base, 0.0)) == digest(M.mastery(base + fast, 0.0))


def test_void_equals_delete():
    base = mk(4, 1)
    extra = E("bad", 0.0, "quiz_item", "k", score=0.0)
    voided = E("bad", 0.0, "quiz_item", "k", score=0.0, void=True)
    assert digest(M.mastery(base, 0.0)) == digest(M.mastery(base + [voided], 0.0))
    assert digest(M.mastery(base, 0.0)) != digest(M.mastery(base + [extra], 0.0))


def test_decay_and_stale():
    led = mk(0, 0) + [E(f"c{i}", 0.0, "coding_item", "k", score=1.0, difficulty="hard", timed=True) for i in range(5)]
    fresh, later = M.mastery(led, 0.0)["k"], M.mastery(led, 400.0)["k"]
    assert fresh["status"] == "MASTERED" and later["status"] == "STALE"
    assert later["proven"] < fresh["proven"] and later["estimate"] < fresh["estimate"]
    assert later["estimate"] > M.PRIOR_A / M.W                    # decays toward the prior, never below it


def test_difficulty_asymmetry():
    hard_ok = M.mastery([E("a", 0, "quiz_item", "k", score=1.0, difficulty="hard")], 0)["k"]["estimate"]
    easy_ok = M.mastery([E("a", 0, "quiz_item", "k", score=1.0, difficulty="easy")], 0)["k"]["estimate"]
    hard_no = M.mastery([E("a", 0, "quiz_item", "k", score=0.0, difficulty="hard")], 0)["k"]["estimate"]
    easy_no = M.mastery([E("a", 0, "quiz_item", "k", score=0.0, difficulty="easy")], 0)["k"]["estimate"]
    assert hard_ok > easy_ok and easy_no < hard_no


def test_prerequisite_direction():
    parent = {"arrays": "dsa", "trees": "dsa"}
    edges = [("arrays", "trees")]
    ok_post = M.mastery(mk(3, 0, node="trees", src="coding_item"), 0, edges, parent)
    assert ok_post["arrays"]["status"] == "INFERRED" and ok_post["arrays"]["tested_mass"] == 0
    assert not ok_post["arrays"]["demonstrated"]                  # inference never proves anything
    fail_pre = M.mastery(mk(0, 3, node="arrays"), 0, edges, parent)
    none = M.mastery([], 0, edges, parent)
    assert fail_pre["trees"]["estimate"] < none["trees"]["estimate"]
    ok_pre = M.mastery(mk(3, 0, node="arrays"), 0, edges, parent)   # success on pre says nothing direct about post
    assert "inferred" not in str(ok_pre["trees"]["status"]).lower()


def test_skill_needs_breadth():
    parent = {"t1": "s", "t2": "s", "t3": "s", "t4": "s"}
    narrow = M.mastery(mk(12, 0, node="t1", src="coding_item", difficulty="hard"), 0, (), parent)
    assert not narrow["s"]["demonstrated"]
    broad = []
    for t in ("t1", "t2", "t3"):
        broad += mk(3, 0, node=t, src="coding_item", difficulty="hard")
    assert M.mastery(broad, 0, (), parent)["s"]["demonstrated"]


def test_mismatch_flags_and_repeated_miss():
    led = [E("s", 0, "self_declared", "k", score=0.85), E("g", 0, "course_grade", "k", score=0.85)]
    led += mk(1, 2, ts=1.0) + mk(0, 3, ts=9.0)
    r = M.mastery(led, 10.0)["k"]
    assert {"claim_vs_tested", "grade_vs_tested", "repeated_miss"} <= set(r["flags"])


def test_learning_event_discounts_old_tests_but_proves_nothing():
    only_done = M.mastery([E(f"L{i}", float(i), "module_completion", "k") for i in range(5)], 10.0)
    assert only_done.get("k", M.readout({}))["status"] == "UNKNOWN"          # completion alone is not evidence
    old_fail = mk(0, 6, ts=0.0)
    retest = mk(4, 0, ts=20.0)
    plain = M.mastery(old_fail + retest, 20.0)["k"]
    studied = M.mastery(old_fail + [E("L", 10.0, "module_completion", "k")] + retest, 20.0)["k"]
    assert studied["tested_estimate"] > plain["tested_estimate"]            # old failures count half
    before = M.mastery(old_fail, 9.0)["k"]
    after = M.mastery(old_fail + [E("L", 10.0, "module_completion", "k")], 11.0)["k"]
    assert not after["demonstrated"] and after["tested_mass"] < before["tested_mass"]
    assert abs(after["tested_estimate"] - before["tested_estimate"]) < 0.12  # wider, not rosier


def test_goal_readiness():
    led = [E(f"c{i}", 0.0, "coding_item", "dsa", score=1.0, difficulty="hard", timed=True) for i in range(6)]
    out = M.mastery(led, 0.0)
    score, gaps = M.goal_readiness(out, {"dsa": (2.0, 0.70), "os": (1.0, 0.60)})
    assert 0.0 < score < 1.0 and [g[0] for g in gaps] == ["os"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} tests passed")
