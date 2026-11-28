"""Python engine harness: one image, three runners, picked by params["runner"].

    run.py <input> <out_dir> <params.json>

- ``code`` (default): a stdin/stdout program (``.py``), run once per test input, like the C++ harness.
  It runs with ``-S``, so only the standard library can be imported.
- ``sql``: one SELECT statement (``.sql``), run in a fresh in-memory DuckDB once per dataset group.
- ``notebook``: a Jupyter notebook (``.ipynb``); its code cells run in order in one Python process,
  then the variables named in ``params["extract"]`` are reported.

Runs as root inside the network-less executor. Everything the student controls runs as
$SANDBOX_USER via sandbox.run, in a private working folder; params.json (test inputs, datasets)
stays in a root-only folder. Expected answers are never here: the coordinator compares them.
"""

import json
import os
import re
import shutil
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import sandbox  # noqa: E402

PY = sys.executable
SQL_KERNEL = HERE / "sql_kernel.py"
NB_KERNEL = HERE / "nb_kernel.py"
NB_MARKER = b"\x1eNOTEBOOK-RESULT "
MAX_SOURCE_IN_MODEL = 20_000
MAX_DIAGNOSTICS = 20_000
SANDBOX_ENV = {
	"PATH": "/usr/local/bin:/usr/bin:/bin",
	"LANG": "C.UTF-8",
	"PYTHONDONTWRITEBYTECODE": "1",
	"PYTHONHASHSEED": "0",
	"OMP_NUM_THREADS": "1",
	"OPENBLAS_NUM_THREADS": "1",
	"MKL_NUM_THREADS": "1",
	"MPLBACKEND": "Agg",
}


def python_version() -> str:
	v = sys.version_info
	return f"Python {v.major}.{v.minor}.{v.micro}"


def private_dir(path: Path, owner: tuple[int, int] | None) -> Path:
	path.mkdir(parents=True, exist_ok=True)
	if owner:
		os.chown(path, *owner)
	os.chmod(path, 0o700)
	return path


def give(path: Path, owner: tuple[int, int] | None) -> None:
	if owner:
		os.chown(path, *owner)


def clear(folder: Path) -> None:
	for leftover in folder.iterdir():
		shutil.rmtree(leftover) if leftover.is_dir() and not leftover.is_symlink() else leftover.unlink()


def classify(res: sandbox.RunResult, time_limit_s: float, memory_mb: int) -> str:
	err = res.stderr.decode(errors="replace")
	if res.status == "timeout" or res.cpu_s > time_limit_s:
		return "time_limit"
	if res.stdout_truncated or res.signal == signal.SIGXFSZ:
		return "output_limit"
	if res.status in ("killed", "error") and ("MemoryError" in err or "Cannot allocate memory" in err or res.max_rss_mb >= 0.9 * memory_mb):
		return "memory_limit"
	if res.status in ("killed", "error"):
		return "runtime_error"
	return "ok"


def last_error_line(stderr: bytes) -> str:
	"""The `ValueError: ...` line of a traceback, without file paths of the sandbox."""
	lines = [ln for ln in stderr.decode(errors="replace").strip().splitlines() if ln.strip()]
	return lines[-1][:300] if lines else ""


class Ctx:
	def __init__(self, out_dir: str, params: dict):
		self.out = Path(out_dir)
		self.params = params
		self.user = os.environ.get("SANDBOX_USER") if os.geteuid() == 0 else None
		self.owner = sandbox.user_ids(self.user)
		work = self.out.parent
		self.caps = private_dir(work / "caps", None)  # root only: inputs and captured outputs
		self.build = private_dir(work / "build", self.owner)
		self.run_dir = private_dir(work / "run", self.owner)

	def env(self, home: Path) -> dict[str, str]:
		return {**SANDBOX_ENV, "HOME": str(home), "TMPDIR": str(home), "MPLCONFIGDIR": str(home)}

	def write_model(self, model: dict) -> None:
		(self.out / "model.json").write_text(json.dumps(model))


# ── code: stdin/stdout programs ──────────────────────────────────────────────

# Compiles the file without running it; the SyntaxError lands on stderr.
SYNTAX_CHECK = "import sys\nsrc = open('main.py', 'rb').read()\ncompile(src, 'main.py', 'exec')\n"


def run_code(source: Path, ctx: Ctx) -> None:
	p = ctx.params
	time_limit = float(p.get("time_limit_s", 3))
	memory_mb = int(p.get("memory_mb", 256))
	output_kb = int(p.get("output_kb", 1024))
	src_text = source.read_text(encoding="utf-8", errors="replace")
	shutil.copyfile(source, ctx.build / "main.py")
	give(ctx.build / "main.py", ctx.owner)

	model = {"application": "python", "app_version": python_version(), "source": src_text[:MAX_SOURCE_IN_MODEL], "tests": [], "warnings": 0}
	check = sandbox.run(
		[PY, "-I", "-B", "-S", "-c", SYNTAX_CHECK],
		cwd=ctx.build,
		env=ctx.env(ctx.build),
		user=ctx.user,
		limits=sandbox.Limits(timeout_s=20, memory_mb=1024, file_mb=1, nproc=16),
		capture_dir=ctx.caps / "syntax",
	)
	model["compiled"] = check.status == "ok"
	if model["compiled"]:
		model["diagnostics"] = ""
	elif check.status == "timeout":
		model["diagnostics"] = "The syntax check timed out."
	else:
		tb = check.stderr.decode(errors="replace")
		# Keep the part that points at the student's file (File "main.py", line N ... SyntaxError: ...).
		at = tb.find('File "main.py"')
		model["diagnostics"] = (tb[at:] if at >= 0 else tb)[:MAX_DIAGNOSTICS]

	if model["compiled"]:
		for test in p.get("tests", []):
			tid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(test.get("id", "t")))
			stdin = ctx.caps / f"{tid}.in"
			stdin.write_text(str(test.get("input", "")))
			clear(ctx.run_dir)
			res = sandbox.run(
				[PY, "-I", "-B", "-S", str(ctx.build / "main.py")],
				cwd=ctx.run_dir,
				env=ctx.env(ctx.run_dir),
				user=ctx.user,
				stdin_path=stdin,
				limits=sandbox.Limits(timeout_s=time_limit * 2 + 1, cpu_s=time_limit + 1, memory_mb=memory_mb, file_mb=max(1, output_kb // 1024 + 1), nproc=16),
				capture_dir=ctx.caps / tid,
				stdout_cap=output_kb * 1024,
			)
			status = classify(res, time_limit, memory_mb)
			model["tests"].append(
				{
					"id": test.get("id"),
					"group": test.get("group"),
					"status": status,
					"exit_code": res.exit_code,
					"signal": res.signal,
					"time_ms": round(res.cpu_s * 1000, 1),
					"max_rss_mb": res.max_rss_mb,
					"stdout": res.stdout.decode(errors="replace"),
					"stderr": res.stderr.decode(errors="replace")[:16_000] if p.get("playground") else "",  # playground: show the program's own errors
					"error": last_error_line(res.stderr) if status == "runtime_error" else "",
				}
			)
	ctx.write_model(model)


# ── sql: one SELECT in DuckDB ────────────────────────────────────────────────

SAFE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}\.csv$")


def run_sql(source: Path, ctx: Ctx) -> None:
	p = ctx.params
	time_limit = float(p.get("time_limit_s", 10))
	memory_mb = int(p.get("memory_mb", 1024))
	query = source.read_text(encoding="utf-8", errors="replace")
	model: dict = {"application": "duckdb", "app_version": None, "source": query[:MAX_SOURCE_IN_MODEL], "results": []}
	# DuckDB enforces its own memory limit; an address-space rlimit breaks its allocator, which reserves
	# virtual memory up front. Plain SQL can't allocate outside DuckDB, and the container has a cgroup limit.
	settings = {"max_rows": int(p.get("max_rows", 1000)), "duckdb_memory_mb": max(64, memory_mb // 2), "playground": bool(p.get("playground"))}

	for group, files in (p.get("datasets") or {}).items():
		clear(ctx.run_dir)
		tables = []
		for name, text in files.items():
			if not SAFE_NAME.match(name):
				continue
			(ctx.run_dir / name).write_text(text)
			give(ctx.run_dir / name, ctx.owner)
			tables.append(name)
		(ctx.run_dir / "query.sql").write_text(query)
		(ctx.run_dir / "kernel.json").write_text(json.dumps({**settings, "tables": tables}))
		for f in ("query.sql", "kernel.json"):
			give(ctx.run_dir / f, ctx.owner)
		res = sandbox.run(
			[PY, "-I", "-B", str(SQL_KERNEL)],
			cwd=ctx.run_dir,
			env=ctx.env(ctx.run_dir),
			user=ctx.user,
			limits=sandbox.Limits(timeout_s=time_limit * 2 + 2, cpu_s=time_limit + 2, memory_mb=0, file_mb=64, nproc=16),
			capture_dir=ctx.caps / f"sql-{group}",
			stdout_cap=16 * sandbox.MB,
		)
		entry: dict = {"group": group, "status": classify(res, time_limit + 2, memory_mb), "time_ms": round(res.cpu_s * 1000, 1)}
		try:
			out = json.loads(res.stdout.decode(errors="replace") or "{}")
		except json.JSONDecodeError:
			out = {}
		if entry["status"] in ("ok", "runtime_error") and isinstance(out, dict) and out:
			model["app_version"] = model["app_version"] or out.get("version")
			if out.get("error"):
				err = str(out["error"])
				entry.update(status="memory_limit" if "Out of Memory Error" in err else "sql_error", error=err[:2000])
				if "statements" in out:
					entry.update(statements=out["statements"][:200], columns=out.get("columns") or [], rows=out.get("rows") or [])
			else:
				entry.update(status="ok", columns=out.get("columns") or [], rows=out.get("rows") or [], truncated=bool(out.get("truncated")))
			if "statements" in out:  # playground: what each statement did
				entry["statements"] = out["statements"][:200]
		elif entry["status"] == "ok":
			entry.update(status="runtime_error", error=last_error_line(res.stderr))
		model["results"].append(entry)
	model["app_version"] = f"DuckDB {model['app_version']}" if model["app_version"] else "DuckDB"
	ctx.write_model(model)


# ── notebook: cells in order, then the named variables ───────────────────────

MAGIC = re.compile(r"^\s*[%!]", re.M)


def notebook_cells(path: Path) -> list[str]:
	nb = json.loads(path.read_text(encoding="utf-8"))
	cells = []
	for cell in nb.get("cells") or []:
		if not isinstance(cell, dict) or cell.get("cell_type") != "code":
			continue
		src = cell.get("source") or ""
		cells.append("".join(src) if isinstance(src, list) else str(src))
	return cells


def run_notebook(source: Path, ctx: Ctx) -> None:
	p = ctx.params
	time_limit = float(p.get("time_limit_s", 60))
	memory_mb = int(p.get("memory_mb", 1536))
	model: dict = {"application": "python", "app_version": python_version(), "source": "", "cells": [], "values": {}, "completed": False}
	try:
		cells = notebook_cells(source)
	except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
		model["fatal"] = {"code": "invalid_file", "message": "The notebook is not valid .ipynb JSON."}
		ctx.write_model(model)
		return
	model["source"] = "\n\n# ── next cell ──\n".join(cells)[:MAX_SOURCE_IN_MODEL]
	for i, src in enumerate(cells, 1):
		if MAGIC.search(src):
			model["cells"] = [{"index": i, "status": "error", "output": "", "error": "IPython magics and shell commands (lines starting with % or !) are not supported. Use plain Python."}]
			ctx.write_model(model)
			return

	for name, text in (p.get("files") or {}).items():
		if SAFE_NAME.match(name):
			(ctx.run_dir / name).write_text(text)
			give(ctx.run_dir / name, ctx.owner)
	(ctx.run_dir / "kernel.json").write_text(json.dumps({"cells": cells, "extract": [str(x) for x in p.get("extract") or []]}))
	give(ctx.run_dir / "kernel.json", ctx.owner)
	res = sandbox.run(
		[PY, "-I", "-B", str(NB_KERNEL)],
		cwd=ctx.run_dir,
		env=ctx.env(ctx.run_dir),
		user=ctx.user,
		limits=sandbox.Limits(timeout_s=time_limit * 1.5 + 5, cpu_s=time_limit + 5, memory_mb=memory_mb, file_mb=64, nproc=32),
		capture_dir=ctx.caps / "notebook",
		stdout_cap=24 * sandbox.MB,
	)
	at = res.stdout.rfind(NB_MARKER)
	out = None
	if at >= 0:
		try:
			out = json.loads(res.stdout[at + len(NB_MARKER) :].decode(errors="replace").strip())
		except json.JSONDecodeError:
			out = None
	status = classify(res, time_limit + 5, memory_mb)
	if isinstance(out, dict):
		model.update(cells=out.get("cells") or [], values=out.get("values") or {}, completed=bool(out.get("completed")))
	if not isinstance(out, dict) or status != "ok":
		reason = {
			"time_limit": f"The notebook did not finish within {time_limit:.0f} seconds.",
			"memory_limit": f"The notebook ran out of memory ({memory_mb} MB).",
			"output_limit": "The notebook printed too much output.",
		}.get(status, last_error_line(res.stderr) or "The notebook stopped unexpectedly.")
		model["cells"] = (model["cells"] or []) + [{"index": None, "status": "error", "output": "", "error": reason}]
		model["completed"] = False
	ctx.write_model(model)


RUNNERS = {"code": run_code, "sql": run_sql, "notebook": run_notebook}


def main(source: str, out_dir: str, params_path: str) -> None:
	params = json.loads(Path(params_path).read_text())
	runner = RUNNERS.get(params.get("runner", "code"))
	if runner is None:
		raise SystemExit(f"unknown runner {params.get('runner')!r}")
	runner(Path(source), Ctx(out_dir, params))


if __name__ == "__main__":
	if len(sys.argv) != 4:
		print("usage: run.py <input> <out_dir> <params.json>", file=sys.stderr)
		sys.exit(2)
	main(*sys.argv[1:])
