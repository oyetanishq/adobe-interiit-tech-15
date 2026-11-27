"""Assemble a minimal OpenFOAM runtime from a traced workload.

    bash -c 'source $FOAM_BASHRC WM_MPLIB=dummy; python3 slim_openfoam.py <strace log> <dest>'

Keeps: files the workload opened, the programs the harness calls, OpenFOAM's etc/ and
bin/ scripts, Python 3 with its standard library, and the shared-library closure (ldd,
resolved with the OpenFOAM environment) of all of it. MPI, GPU runtimes and the other
~300 OpenFOAM programs are left behind.
"""

import glob
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FOAM = Path(os.environ["WM_PROJECT_DIR"])
APPBIN = Path(os.environ["FOAM_APPBIN"])
PROGRAMS = ["icoFoam", "simpleFoam", "pimpleFoam", "blockMesh", "checkMesh", "foamDictionary", "postProcess", "foamListTimes"]
SKIP_PREFIXES = ("/proc", "/sys", "/dev", "/tmp", "/jobs", "/trace", "/app", "/run", "/etc/passwd", "/etc/group", "/etc/shadow", "/etc/ld.so.cache", "/root")

trace_log, dest = Path(sys.argv[1]), Path(sys.argv[2])
keep: set[Path] = set()


def add(p: Path) -> None:
	while True:
		if not (p.exists() or p.is_symlink()) or p in keep:
			return
		keep.add(p)
		if not p.is_symlink():
			return
		target = Path(os.readlink(p))
		p = Path(os.path.normpath(target if target.is_absolute() else p.parent / target))


STDLIB_SKIP = {"test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data", "__pycache__"}


def add_tree(root: Path, skip: set[str] = frozenset()) -> None:  # type: ignore[assignment]
	for dirpath, dirnames, filenames in os.walk(root):
		dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith("config-")]
		for name in filenames:
			add(Path(dirpath) / name)


# 1. Files the workload opened (outside scratch locations).
for path in sorted(set(re.findall(r'"(/[^"]+)"', trace_log.read_text()))):
	if path.startswith(SKIP_PREFIXES):
		continue
	p = Path(path)
	if p.is_file():
		add(p)

# 2. Programs the harness runs, OpenFOAM's environment scripts and dictionaries.
for prog in PROGRAMS:
	add(APPBIN / prog)
add_tree(FOAM / "etc")
add_tree(FOAM / "bin")
for name in ("python3", *(os.path.basename(p) for p in glob.glob("/usr/bin/python3.*"))):
	add(Path("/usr/bin") / name)
for stdlib in glob.glob("/usr/lib/python3*"):
	add_tree(Path(stdlib), STDLIB_SKIP)

# 3. Shared-library closure.
pending = [p for p in keep if p.is_file() and not p.is_symlink()]
seen: set[Path] = set()
while pending:
	elf = pending.pop()
	if elf in seen:
		continue
	seen.add(elf)
	with open(elf, "rb") as fh:
		if fh.read(4) != b"\x7fELF":
			continue
	out = subprocess.run(["ldd", str(elf)], capture_output=True, text=True).stdout
	for line in out.splitlines():
		if "not found" in line:
			print(f"WARNING: {elf}: {line.strip()}", file=sys.stderr)
		m = re.search(r"=> (/\S+)|^\s*(/\S+) \(", line)
		if m:
			lib = Path(m.group(1) or m.group(2))
			before = len(keep)
			add(lib)
			if len(keep) != before:
				pending.append(Path(os.path.realpath(lib)))

# 4. Copy, preserving symlinks. Parent directories are resolved first, so paths reached through
#    merged-/usr links (/lib -> usr/lib, /bin -> usr/bin) land in the real directory.
total = 0
for p in sorted({Path(os.path.realpath(k.parent)) / k.name for k in keep}):
	target = dest / p.relative_to("/")
	target.parent.mkdir(parents=True, exist_ok=True)
	if p.is_symlink():
		if not target.is_symlink():
			os.symlink(os.readlink(p), target)
	elif p.is_file():
		shutil.copy2(p, target)
		total += p.stat().st_size
print(f"slim OpenFOAM runtime: {len(keep)} files, {total / 1048576:.0f} MB")
