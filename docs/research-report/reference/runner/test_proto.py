import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from runner_core import run_once, Limits, same_output
py = sys.executable
mac = sys.platform == "darwin"
base = dict(as_bytes=0 if mac else 512 * 2**20, nproc=0 if mac else 32)   # RLIMIT_AS/NPROC are Linux-only here
d = tempfile.mkdtemp()
def w(name, src):
    path = os.path.join(d, name); open(path, "w").write(src); return path
cases = {
 "AC sum":        (w("a.py", "print(sum(map(int, input().split())))"), b"1 2 3\n", Limits(**base)),
 "RE exception":  (w("b.py", "raise ValueError('boom')"), b"", Limits(**base)),
 "TLE cpu loop":  (w("c.py", "while True: pass"), b"", Limits(cpu_s=1, wall_s=5, **base)),
 "TLE sleep":     (w("e.py", "import time; time.sleep(60)"), b"", Limits(cpu_s=1, wall_s=1.5, **base)),
 "OLE yes bomb":  (w("f.py", "while True: print('x'*100000)"), b"", Limits(cpu_s=5, wall_s=8, out_bytes=200000, **base)),
 "FSIZE bomb":    (w("g.py", "f=open('big','wb')\nwhile True: f.write(b'0'*65536); f.flush()"), b"", Limits(cpu_s=3, wall_s=6, fsize_bytes=1*2**20, **base)),
 "NOFILE bomb":   (w("h.py", "fs=[open(__file__) for _ in range(10000)]"), b"", Limits(**base)),
 "stdin ignored big": (w("i.py", "print('ok')"), b"x" * 5_000_000, Limits(**base)),
 "setsid escapee": (w("j.py", "import os,time\nif os.fork()==0:\n    os.setsid(); time.sleep(30)\nprint('parent done')"), b"", Limits(cpu_s=1, wall_s=3, **base)),
}
for name, (path, stdin, lim) in cases.items():
    r = run_once([py, "-B", path], stdin, lim, cwd=d)
    print(f"{name:20s} -> {r['status']:3s} exit={r['exit_code']} sig={r['signal']} cpu={r['cpu_s']} wall={r['wall_s']} out={len(r['stdout'])}B err={r['stderr_tail'].strip().splitlines()[-1][:70] if r['stderr_tail'].strip() else ''}")
r = run_once([py, "-B", cases["AC sum"][0]], b"1 2 3\n", Limits(**base), cwd=d)
print("compare exact:", same_output(r["stdout"], b"6"), "| ws-insensitive:", same_output(b"1  2\n3\n\n", b"1 2 3"), "| float tol:", same_output(b"0.3333334", b"0.3333333", 1e-6), "| mismatch:", same_output(b"7", b"6"))
# repeatability: same submission 10 times -> identical status set
print("10 reruns:", {run_once([py, "-B", cases["AC sum"][0]], b"4 5\n", Limits(**base), cwd=d)["status"] for _ in range(10)})
