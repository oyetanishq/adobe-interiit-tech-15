"""Supervisor core: run one command under limits, return a structured result.
No verdict on correctness is made here: expected outputs never enter the runner."""
import os, signal, subprocess, sys, threading, time
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCH = os.path.join(HERE, "launch.py")
CLEAN_ENV = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
    "PYTHONHASHSEED": "0",             # repeatable str/bytes hashing -> repeatable set order
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONIOENCODING": "utf-8",
    "PYTHONSAFEPATH": "1",
}

@dataclass
class Limits:
    cpu_s: float = 2.0
    wall_s: float = 6.0
    as_bytes: int = 512 * 1024 * 1024
    fsize_bytes: int = 8 * 1024 * 1024
    nproc: int = 32
    nofile: int = 64
    out_bytes: int = 1 * 1024 * 1024

def _pump(stream, buf, cap, overflow):
    while True:
        chunk = stream.read1(65536)
        if not chunk:
            return
        room = cap - len(buf)
        if room > 0:
            buf.extend(chunk[:room])
        if len(chunk) > room:
            overflow.set()             # output limit exceeded: main loop kills the process group
            return

def _feed(stream, data):
    try:
        stream.write(data)
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass

def run_once(cmd, stdin_data=b"", lim=Limits(), cwd=None, uid=None, gid=None):
    import math
    argv = [sys.executable, "-I", LAUNCH,
            str(math.ceil(lim.cpu_s)), str(lim.as_bytes), str(lim.fsize_bytes),
            str(lim.nproc), str(lim.nofile), "--", *cmd]
    kw = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
              cwd=cwd, env=CLEAN_ENV, start_new_session=True, close_fds=True)
    if uid is not None:                # privilege separation: needs CAP_SETUID/CAP_SETGID in the supervisor
        kw.update(user=uid, group=gid, extra_groups=())
    t0 = time.monotonic()
    p = subprocess.Popen(argv, **kw)
    out, err, overflow = bytearray(), bytearray(), threading.Event()
    threads = [threading.Thread(target=_pump, args=(p.stdout, out, lim.out_bytes, overflow), daemon=True),
               threading.Thread(target=_pump, args=(p.stderr, err, 64 * 1024, threading.Event()), daemon=True),
               threading.Thread(target=_feed, args=(p.stdin, stdin_data), daemon=True)]
    for t in threads:
        t.start()
    killed_for = None
    while True:
        pid, status, ru = os.wait4(p.pid, os.WNOHANG)
        if pid:
            break
        if overflow.is_set():
            killed_for = killed_for or "OLE"
        elif time.monotonic() - t0 > lim.wall_s:
            killed_for = killed_for or "WALL"
        if killed_for:
            try:
                os.killpg(p.pid, signal.SIGKILL)   # needs same UID or CAP_KILL
            except ProcessLookupError:
                pass
        time.sleep(0.01)
    p.returncode = status                  # tell subprocess the child is reaped
    wall = time.monotonic() - t0
    for t in threads[:2]:
        t.join(timeout=1.0)
    cpu = ru.ru_utime + ru.ru_stime
    sig = os.WTERMSIG(status) if os.WIFSIGNALED(status) else None
    code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else None
    if killed_for == "OLE":
        st = "OLE"
    elif killed_for == "WALL" or cpu > lim.cpu_s or sig in (signal.SIGXCPU,):
        st = "TLE"
    elif sig is not None:
        st = "RE"                          # SIGSEGV, SIGABRT, SIGKILL(oom) ...
    elif code != 0:
        st = "MLE" if b"MemoryError" in bytes(err[-2000:]) else "RE"
    else:
        st = "OK"                          # ran to completion: the BACKEND decides AC vs WA
    return {"status": st, "exit_code": code, "signal": sig, "cpu_s": round(cpu, 3), "wall_s": round(wall, 3),
            "stdout": bytes(out), "stderr_tail": bytes(err[-2000:]).decode("utf-8", "replace")}

# ---------- backend side (trusted): pure, deterministic comparison ----------
def tokens(b):
    return b.decode("utf-8", "replace").split()

def same_output(got: bytes, expected: bytes, float_tol=None):
    g, e = tokens(got), tokens(expected)      # ICPC rule: any whitespace run is equivalent
    if len(g) != len(e):
        return False
    for x, y in zip(g, e):
        if x == y:
            continue
        if float_tol is None:
            return False
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            return False
        if abs(fx - fy) > float_tol * max(1.0, abs(fy)):
            return False
    return True
