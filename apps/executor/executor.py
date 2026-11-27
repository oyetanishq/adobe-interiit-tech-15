"""Grader executor: runs engine jobs from the shared /jobs volume. No network, no Redis, no secrets.

Job protocol (one folder per engine, see docs/PLAN.md §11):

    /jobs/<engine>/inbox/<token>/{input.<ext>, job.json}     written by the API (atomic rename)
    /jobs/<engine>/running/<token>/                          claimed here with rename()
    /jobs/<engine>/done/<token>/{result.json, out/…}         handed to the coordinator

``job.json``: ``{"token", "engine", "ext", "timeout_s", "params": {...}}``.
``result.json``: ``{"status": "ok"|"timeout"|"crash", "message", "exit_code", "duration_s"}``.

The engine program is ``$ENGINE_CMD <input> <out_dir> <params.json>`` and must
write ``<out_dir>/model.json``. File-processing engines (FreeCAD, DWSIM) run as
the sandbox user directly (``ENGINE_USER=sandbox``). Harness engines (C++,
OpenFOAM) run as this process's user and sandbox the student-controlled steps
themselves via ``sandbox.run``.

    python executor.py              # serve forever
    python executor.py run IN OUT [PARAMS.json]   # one-off run (smoke tests, reference builds)
"""

from __future__ import annotations

import json
import logging
import os
import shlex
import shutil
import stat
import sys
import time
from pathlib import Path

import sandbox

log = logging.getLogger("executor")

ENGINE = os.environ.get("EXECUTOR_ENGINE", "")
JOBS = Path(os.environ.get("JOBS_DIR", "/jobs")) / ENGINE
WORK_ROOT = Path(os.environ.get("WORK_DIR", "/tmp/grader-work"))
ENGINE_CMD = shlex.split(os.environ.get("ENGINE_CMD", ""))
ENGINE_USER = os.environ.get("ENGINE_USER") or None  # run the engine itself as this user
SANDBOX_USER = os.environ.get("SANDBOX_USER", "sandbox")
ENGINE_ENV = [k.strip() for k in os.environ.get("ENGINE_ENV_PASSTHROUGH", "").split(",") if k.strip()]
MAX_MEMORY_MB = int(os.environ.get("ENGINE_MAX_MEMORY_MB", "0"))
RESULT_UID = int(os.environ.get("RESULT_UID", "10001"))
DEFAULT_TIMEOUT_S = float(os.environ.get("JOB_TIMEOUT_S", "180"))
MAX_OUTPUT_FILE = 64 * sandbox.MB
MAX_OUTPUT_FILES = 20
POLL_S = float(os.environ.get("POLL_S", "0.25"))


def engine_env(home: Path) -> dict[str, str]:
	env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home), "TMPDIR": str(home), "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
	if not ENGINE_USER:  # harness engines need to know whom to drop to
		env["SANDBOX_USER"] = SANDBOX_USER
	for key in ENGINE_ENV:
		if key in os.environ:
			env[key] = os.environ[key]
	return env


def prepare(token: str, job_dir: Path, job: dict) -> tuple[Path, Path, Path, Path]:
	"""Private work area on tmpfs: in/ (read-only input + params), out/, home/."""
	work = WORK_ROOT / token
	shutil.rmtree(work, ignore_errors=True)
	inp, out, home = work / "in", work / "out", work / "home"
	for d in (inp, out, home):
		d.mkdir(parents=True)
	src = job_dir / f"input{job['ext']}"
	if not stat.S_ISREG(os.lstat(src).st_mode):
		raise ValueError("job input is not a regular file")
	target = inp / src.name
	shutil.copyfile(src, target)
	params = inp / "params.json"
	params.write_text(json.dumps(job.get("params") or {}))
	for f in (target, params):
		os.chmod(f, 0o444)
	ids = sandbox.user_ids(ENGINE_USER) if os.geteuid() == 0 else None
	if ids:  # file-processing engine runs as the sandbox user: it may read its input
		os.chmod(work, 0o755)
		os.chmod(inp, 0o755)
		for d in (out, home):
			os.chown(d, *ids)
	else:  # harness engine: inputs/params (e.g. every test input) stay root-only
		os.chmod(work, 0o711)
		os.chmod(inp, 0o700)
	return target, params, out, home


def collect(out: Path, dest: Path) -> list[str]:
	"""Copy regular files only (never follow symlinks the engine may have planted)."""
	dest.mkdir(parents=True, exist_ok=True)
	copied = []
	for entry in sorted(os.scandir(out), key=lambda e: e.name)[:MAX_OUTPUT_FILES]:
		st = os.lstat(entry.path)
		if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_OUTPUT_FILE:
			continue
		fd = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW)
		with os.fdopen(fd, "rb") as src, open(dest / entry.name, "wb") as dst:
			shutil.copyfileobj(src, dst)
		copied.append(entry.name)
	return copied


def run_engine(input_path: Path, params: Path, out: Path, home: Path, timeout_s: float) -> sandbox.RunResult:
	return sandbox.run(
		ENGINE_CMD + [str(input_path), str(out), str(params)],
		cwd=home,
		env=engine_env(home),
		user=ENGINE_USER,
		limits=sandbox.Limits(timeout_s=timeout_s, memory_mb=MAX_MEMORY_MB, file_mb=1024),
		capture_dir=home.parent / "logs",
	)


def chown_tree(root: Path, uid: int) -> None:
	if os.geteuid() != 0:
		return
	for dirpath, dirnames, filenames in os.walk(root):
		for name in [dirpath, *(os.path.join(dirpath, n) for n in dirnames + filenames)]:
			os.lchown(name, uid, uid)


def run_job(token: str) -> None:
	job_dir = JOBS / "running" / token
	started = time.monotonic()
	result = {"status": "crash", "message": "The engineering application could not process this file.", "exit_code": None}
	try:
		job = json.loads((job_dir / "job.json").read_text())
		timeout_s = float(job.get("timeout_s") or DEFAULT_TIMEOUT_S)
		input_path, params, out, home = prepare(token, job_dir, job)
		res = run_engine(input_path, params, out, home, timeout_s)
		files = collect(out, job_dir / "out")
		result["exit_code"] = res.exit_code
		if res.status == "timeout":
			result.update(status="timeout", message=f"The engineering application did not finish within {timeout_s:.0f} seconds.")
		elif "model.json" in files:
			result.update(status="ok", message="")
		if result["status"] != "ok" or res.status != "ok":
			log.warning("job %s… engine %s (exit %s, signal %s): %s", token[:6], res.status, res.exit_code, res.signal, res.stderr[-1500:].decode(errors="replace"))
	except Exception as e:  # never let one job take the loop down
		log.exception("job %s… failed in executor", token[:6])
		result["message"] = "The executor could not run this job."
		result["detail"] = type(e).__name__
	finally:
		result["duration_s"] = round(time.monotonic() - started, 3)
		shutil.rmtree(WORK_ROOT / token, ignore_errors=True)
	for f in job_dir.glob("input.*"):
		f.unlink(missing_ok=True)
	(job_dir / "result.json").write_text(json.dumps(result))
	chown_tree(job_dir, RESULT_UID)
	os.rename(job_dir, JOBS / "done" / token)
	log.info("job %s… %s in %.2fs", token[:6], result["status"], result["duration_s"])


def remove_user_files(uid: int, roots: tuple[str, ...] = ("/tmp", "/dev/shm")) -> None:
	"""Delete anything the sandbox user left in shared writable places, so nothing leaks into the next job."""
	for root in roots:
		for dirpath, dirnames, filenames in os.walk(root, topdown=False):
			for name in filenames + dirnames:
				path = os.path.join(dirpath, name)
				try:
					st = os.lstat(path)
					if st.st_uid == uid:
						shutil.rmtree(path) if stat.S_ISDIR(st.st_mode) else os.unlink(path)
				except (FileNotFoundError, PermissionError, OSError):
					pass


def reap_orphans() -> None:
	"""Collect zombies of sandboxed processes re-parented to us (when running as PID 1 without an init)."""
	while True:
		try:
			pid, _ = os.waitpid(-1, os.WNOHANG)
		except ChildProcessError:
			return
		if pid == 0:
			return


def claim_next() -> str | None:
	inbox = JOBS / "inbox"
	try:
		entries = sorted(os.scandir(inbox), key=lambda e: e.stat().st_mtime)
	except FileNotFoundError:
		return None
	for entry in entries:
		try:
			os.rename(entry.path, JOBS / "running" / entry.name)
			return entry.name
		except (FileNotFoundError, OSError):
			continue  # another executor replica won the race
	return None


def serve() -> None:
	if not ENGINE or not ENGINE_CMD:
		sys.exit("EXECUTOR_ENGINE and ENGINE_CMD must be set")
	for d in ("staging", "inbox", "running", "done"):
		(JOBS / d).mkdir(parents=True, exist_ok=True)
	if os.geteuid() == 0:  # folders belong to the API/coordinator user; the sandbox user gets nothing
		for d in (JOBS, *(JOBS / x for x in ("staging", "inbox", "running", "done"))):
			os.chown(d, RESULT_UID, RESULT_UID)
			os.chmod(d, 0o700)
	WORK_ROOT.mkdir(parents=True, exist_ok=True)
	os.chmod(WORK_ROOT, 0o711)
	log.info("executor %r ready (engine user: %s)", ENGINE, ENGINE_USER or "harness")
	while True:
		token = claim_next()
		if token:
			run_job(token)
			reap_orphans()
			ids = sandbox.user_ids(ENGINE_USER or SANDBOX_USER) if os.geteuid() == 0 else None
			if ids:
				sandbox.kill_user_processes(ids[0])
				remove_user_files(ids[0])
		else:
			time.sleep(POLL_S)


def run_once(input_path: str, out_dir: str, params_file: str | None = None) -> int:
	"""Run the engine on one file outside the job protocol (smoke tests, reference builds).
	Engine params come from ``params_file`` (JSON) or the ENGINE_PARAMS environment variable."""
	token = "manual"
	job_dir = WORK_ROOT / "manual-job"
	shutil.rmtree(job_dir, ignore_errors=True)
	job_dir.mkdir(parents=True)
	ext = Path(input_path).suffix.lower()
	shutil.copyfile(input_path, job_dir / f"input{ext}")
	params = json.loads(Path(params_file).read_text()) if params_file else json.loads(os.environ.get("ENGINE_PARAMS", "{}"))
	inp, par, out, home = prepare(token, job_dir, {"ext": ext, "params": params})
	res = run_engine(inp, par, out, home, DEFAULT_TIMEOUT_S)
	Path(out_dir).mkdir(parents=True, exist_ok=True)
	collect(out, Path(out_dir))
	shutil.rmtree(WORK_ROOT / token, ignore_errors=True)
	shutil.rmtree(job_dir, ignore_errors=True)
	if res.status != "ok":
		sys.stderr.write(res.stderr.decode(errors="replace"))
	return 0 if res.status == "ok" and (Path(out_dir) / "model.json").exists() else 1


if __name__ == "__main__":
	logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
	if len(sys.argv) in (4, 5) and sys.argv[1] == "run":
		sys.exit(run_once(*sys.argv[2:]))
	serve()
