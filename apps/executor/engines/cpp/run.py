"""C++ engine harness: compile the student's source and run it on every test input.

    run.py <source.cpp> <out_dir> <params.json>

Runs as root inside the network-less executor; the compiler and the program run
as $SANDBOX_USER via sandbox.run. params.json (all test inputs) stays in a
root-only folder, each input is handed to the program as an already-open stdin,
and outputs are captured to root-owned files. Expected outputs are never here:
the coordinator compares them.

params: {"std": "c++20", "time_limit_s": 2, "memory_mb": 256, "output_kb": 1024,
         "tests": [{"id", "group", "input"}]}
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import sandbox  # noqa: E402

CXX = os.environ.get("CXX", "g++")
MAX_SOURCE_IN_MODEL = 20_000
ALLOWED_STD = {"c++17", "c++20", "c++23"}


def compiler_version() -> str:
	try:
		v = subprocess.run([CXX, "-dumpfullversion"], capture_output=True, text=True, timeout=10).stdout.strip()
		return f"g++ {v}" if v else "g++"
	except Exception:
		return "g++"


def private_dir(path: Path, owner: tuple[int, int] | None) -> Path:
	path.mkdir(parents=True, exist_ok=True)
	if owner:
		os.chown(path, *owner)
	os.chmod(path, 0o700)
	return path


def classify(res: sandbox.RunResult, time_limit_s: float, memory_mb: int) -> str:
	err = res.stderr.decode(errors="replace")
	if res.status == "timeout" or res.cpu_s > time_limit_s:
		return "time_limit"
	if res.stdout_truncated or res.signal == signal.SIGXFSZ:
		return "output_limit"
	if res.status in ("killed", "error") and ("bad_alloc" in err or "Cannot allocate memory" in err or res.max_rss_mb >= 0.9 * memory_mb):
		return "memory_limit"
	if res.status in ("killed", "error"):
		return "runtime_error"
	return "ok"


def main(source: str, out_dir: str, params_path: str) -> None:
	params = json.loads(Path(params_path).read_text())
	out = Path(out_dir)
	std = params.get("std", "c++20")
	if std not in ALLOWED_STD:
		std = "c++20"
	time_limit = float(params.get("time_limit_s", 2))
	memory_mb = int(params.get("memory_mb", 256))
	output_kb = int(params.get("output_kb", 1024))
	user = os.environ.get("SANDBOX_USER") if os.geteuid() == 0 else None
	owner = sandbox.user_ids(user)

	work = out.parent
	caps = private_dir(work / "caps", None)  # root only: test inputs and captured outputs
	build = private_dir(work / "build", owner)
	run_dir = private_dir(work / "run", owner)
	src_text = Path(source).read_text(encoding="utf-8", errors="replace")
	shutil.copyfile(source, build / "main.cpp")
	if owner:
		os.chown(build / "main.cpp", *owner)

	model = {"application": "cpp", "app_version": compiler_version(), "std": std, "source": src_text[:MAX_SOURCE_IN_MODEL], "tests": []}
	env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(build), "TMPDIR": str(build), "LANG": "C.UTF-8"}
	comp = sandbox.run(
		[CXX, f"-std={std}", "-O2", "-pipe", "-Wall", "-Wextra", "-o", "main", "main.cpp"],
		cwd=build,
		env=env,
		user=user,
		limits=sandbox.Limits(timeout_s=60, memory_mb=2048, file_mb=256, nproc=64),
		capture_dir=caps / "compile",
		stderr_cap=64 * 1024,
	)
	diagnostics = comp.stderr.decode(errors="replace").replace(f"{build}/", "")
	model["compiled"] = comp.status == "ok" and (build / "main").is_file()
	model["warnings"] = len(re.findall(r"\bwarning:", diagnostics))
	model["diagnostics"] = diagnostics[:20_000] if diagnostics else ("Compilation timed out." if comp.status == "timeout" else "")

	if model["compiled"]:
		run_env = {"PATH": "/usr/bin:/bin", "HOME": str(run_dir), "LANG": "C.UTF-8"}
		for test in params.get("tests", []):
			tid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(test.get("id", "t")))
			stdin = caps / f"{tid}.in"
			stdin.write_text(str(test.get("input", "")))
			for leftover in run_dir.iterdir():  # fresh working directory per test
				shutil.rmtree(leftover) if leftover.is_dir() and not leftover.is_symlink() else leftover.unlink()
			res = sandbox.run(
				[str(build / "main")],
				cwd=run_dir,
				env=run_env,
				user=user,
				stdin_path=stdin,
				limits=sandbox.Limits(timeout_s=time_limit * 2 + 1, cpu_s=time_limit + 1, memory_mb=memory_mb, file_mb=max(1, output_kb // 1024 + 1), nproc=16),
				capture_dir=caps / tid,
				stdout_cap=output_kb * 1024,
			)
			model["tests"].append(
				{
					"id": test.get("id"),
					"group": test.get("group"),
					"status": classify(res, time_limit, memory_mb),
					"exit_code": res.exit_code,
					"signal": res.signal,
					"time_ms": round(res.cpu_s * 1000, 1),
					"max_rss_mb": res.max_rss_mb,
					"stdout": res.stdout.decode(errors="replace"),
					"stderr": res.stderr.decode(errors="replace")[:16_000] if params.get("playground") else "",  # playground: show the program's own errors
				}
			)
	(out / "model.json").write_text(json.dumps(model))


if __name__ == "__main__":
	if len(sys.argv) != 4:
		print("usage: run.py <source.cpp> <out_dir> <params.json>", file=sys.stderr)
		sys.exit(2)
	main(*sys.argv[1:])
