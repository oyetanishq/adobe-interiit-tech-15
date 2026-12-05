"""Run one untrusted Python job. Standard library only: this module also runs inside the Modal sandbox.

A job is a dict:
    script   Python source to run as main.py
    stdin    text fed to the process
    files    {name: text} written next to main.py first
    collect  names of files to read back after the run
    timeout  seconds before the process is killed
    memory_mb address-space limit (Linux only)
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAX_STDOUT = 1_000_000
MAX_STDERR = 2_000


def _limit(memory_mb: int):
    def apply():
        try:
            import resource

            limit = memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        except (ImportError, ValueError, OSError):
            pass
        os.setsid()

    return apply


def run_job(job: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="qgen-job-") as folder:
        root = Path(folder)
        for name, content in job.get("files", {}).items():
            path = (root / name).resolve()
            if not path.is_relative_to(root.resolve()):
                return {"ok": False, "error": f"file outside the job folder: {name}"}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        (root / "main.py").write_text(job["script"], encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": folder, "MPLBACKEND": "Agg",
               "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8", "OMP_NUM_THREADS": "1",
               "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        started = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "main.py"], cwd=folder, input=job.get("stdin", ""),
                capture_output=True, text=True, env=env, timeout=job.get("timeout", 10),
                preexec_fn=_limit(job.get("memory_mb", 1536)) if os.name == "posix" else None,
            )
            stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr, code = "time limit exceeded", None
        seconds = time.monotonic() - started
        collected = {}
        for name in job.get("collect", []):
            path = root / name
            if path.is_file():
                collected[name] = path.read_text(encoding="utf-8", errors="replace")
        return {
            "ok": code == 0 and not timed_out,
            "returncode": code,
            "timed_out": timed_out,
            "seconds": round(seconds, 3),
            "stdout": stdout[:MAX_STDOUT],
            "stderr": stderr[-MAX_STDERR:],
            "files": collected,
        }
