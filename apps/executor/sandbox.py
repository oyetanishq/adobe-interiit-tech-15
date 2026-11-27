"""Run an untrusted command with hard limits (stdlib only).

Used by the executor loop and by engine harnesses (C++, OpenFOAM) to run
student-controlled work. Defence layers, from the outside in:

- the executor container has no network, a read-only root filesystem and no secrets;
- the command runs as an unprivileged user (``user=``) that cannot read /jobs;
- its own session/process group, killed as a whole on timeout, plus a sweep of
  every remaining process owned by that user (catches double-forked escapees);
- rlimits: CPU seconds, address space, file size (also caps stdout, which goes
  to a file rather than a pipe), process count, no core dumps.
"""

from __future__ import annotations

import os
import pwd
import resource
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

MB = 1024 * 1024


@dataclass
class Limits:
	timeout_s: float
	cpu_s: float | None = None  # defaults to timeout_s + 1
	memory_mb: int = 0  # 0 = no RLIMIT_AS (the .NET runtime reserves huge address space)
	file_mb: int = 512  # max size of any file written, including stdout
	nproc: int = 0  # max processes for the sandbox user (0 = no limit)
	open_files: int = 256


@dataclass
class RunResult:
	status: str  # ok | timeout | killed (signal) | error (non-zero exit)
	exit_code: int | None
	signal: int | None
	wall_s: float
	cpu_s: float
	max_rss_mb: float
	stdout: bytes = b""
	stderr: bytes = b""
	stdout_truncated: bool = False
	notes: list[str] = field(default_factory=list)


def user_ids(name: str | None) -> tuple[int, int] | None:
	if not name:
		return None
	pw = pwd.getpwnam(name)
	return pw.pw_uid, pw.pw_gid


def kill_user_processes(uid: int) -> int:
	"""SIGKILL every process owned by ``uid`` (except ourselves). Returns how many were killed."""
	killed = 0
	me = os.getpid()
	for entry in os.listdir("/proc"):
		if not entry.isdigit() or int(entry) == me:
			continue
		try:
			if os.stat(f"/proc/{entry}").st_uid == uid:
				os.kill(int(entry), signal.SIGKILL)
				killed += 1
		except (FileNotFoundError, ProcessLookupError, PermissionError):
			pass
	return killed


def _preexec(limits: Limits):
	def apply() -> None:
		cpu = int(limits.cpu_s if limits.cpu_s is not None else limits.timeout_s + 1)
		resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
		resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_mb * MB, limits.file_mb * MB))
		resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
		resource.setrlimit(resource.RLIMIT_NOFILE, (limits.open_files, limits.open_files))
		if limits.memory_mb:
			resource.setrlimit(resource.RLIMIT_AS, (limits.memory_mb * MB, limits.memory_mb * MB))
		if limits.nproc:
			resource.setrlimit(resource.RLIMIT_NPROC, (limits.nproc, limits.nproc))

	return apply


def _read_head(path: Path, cap: int) -> tuple[bytes, bool]:
	try:
		size = path.stat().st_size
		with open(path, "rb") as fh:
			return fh.read(cap), size > cap
	except FileNotFoundError:
		return b"", False


def run(
	cmd: list[str],
	*,
	cwd: Path,
	limits: Limits,
	env: dict[str, str] | None = None,
	user: str | None = None,
	stdin_path: Path | None = None,
	capture_dir: Path,
	stdout_cap: int = 4 * MB,
	stderr_cap: int = 64 * 1024,
) -> RunResult:
	"""Run ``cmd`` and wait for it under ``limits``.

	stdout/stderr are written to files in ``capture_dir`` (which the sandboxed
	process cannot replace: they are opened here and handed over as descriptors).
	"""
	capture_dir.mkdir(parents=True, exist_ok=True)
	out_path, err_path = capture_dir / "stdout", capture_dir / "stderr"
	ids = user_ids(user) if os.geteuid() == 0 else None
	kwargs: dict = {}
	if ids:
		kwargs.update(user=ids[0], group=ids[1], extra_groups=[])

	with open(out_path, "wb") as out, open(err_path, "wb") as err, open(stdin_path or os.devnull, "rb") as stdin:
		started = time.monotonic()
		proc = subprocess.Popen(
			cmd,
			cwd=str(cwd),
			env=env if env is not None else {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},
			stdin=stdin,
			stdout=out,
			stderr=err,
			start_new_session=True,
			preexec_fn=_preexec(limits),
			close_fds=True,
			**kwargs,
		)
		status, exit_code, sig, rusage = "ok", None, None, None
		deadline = started + limits.timeout_s
		while True:
			pid, wstatus, rusage = os.wait4(proc.pid, os.WNOHANG)
			if pid:
				break
			if time.monotonic() > deadline:
				try:
					os.killpg(proc.pid, signal.SIGKILL)
				except ProcessLookupError:
					pass
				_, wstatus, rusage = os.wait4(proc.pid, 0)
				status = "timeout"
				break
			time.sleep(0.002)
		wall = time.monotonic() - started
		proc.returncode = 0  # reaped via wait4; stop Popen from waiting again

	try:  # anything left in the group (or detached) dies now
		os.killpg(proc.pid, signal.SIGKILL)
	except (ProcessLookupError, PermissionError):
		pass
	if ids:
		kill_user_processes(ids[0])

	if status != "timeout":
		if os.WIFSIGNALED(wstatus):
			sig = os.WTERMSIG(wstatus)
			status = "timeout" if sig == signal.SIGXCPU else "killed"
		else:
			exit_code = os.WEXITSTATUS(wstatus)
			status = "ok" if exit_code == 0 else "error"
	stdout, truncated = _read_head(out_path, stdout_cap)
	stderr, _ = _read_head(err_path, stderr_cap)
	return RunResult(
		status=status,
		exit_code=exit_code,
		signal=sig,
		wall_s=round(wall, 4),
		cpu_s=round(rusage.ru_utime + rusage.ru_stime, 4) if rusage else 0.0,
		max_rss_mb=round(rusage.ru_maxrss / 1024, 1) if rusage else 0.0,
		stdout=stdout,
		stderr=stderr,
		stdout_truncated=truncated,
	)
