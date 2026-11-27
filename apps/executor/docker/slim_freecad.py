"""Assemble a minimal FreeCAD runtime filesystem from a traced workload.

    python slim_freecad.py prune-mods                     # drop unused FreeCAD modules (before tracing)
    python slim_freecad.py <strace log> <destination root>

Keeps: files the workload opened, a fixed set of FreeCAD modules, every
OpenCASCADE library, the Python interpreter + standard library, CA certificates,
and the full shared-library closure (ldd) of all of the above. Everything else
in the conda environment (GUI, Qt widgets, VTK, LLVM, FEM, headers, caches…)
is left behind.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

CONDA = Path("/opt/conda")
PYVER = f"python{sys.version_info.major}.{sys.version_info.minor}"
KEEP_MODS = ["Part", "PartDesign", "Sketcher", "Material", "Spreadsheet", "Measure", "Import", "Show"]
KEEP_MOD_LIBS = ["Part", "_PartDesign", "PartDesign", "Sketcher", "Materials", "Spreadsheet", "Measure", "Import", "FreeCAD"]
STDLIB_SKIP = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", f"config-{sys.version_info.major}.{sys.version_info.minor}"}
GLIBC_DIRS = ("/lib/", "/lib64/", "/usr/lib/")

if sys.argv[1:] == ["prune-mods"]:
	# Run before tracing so unused modules' init scripts don't load their libraries.
	for d in (CONDA / "Mod").iterdir():
		if d.name not in KEEP_MODS:
			shutil.rmtree(d)
	sys.exit(0)

trace_log, dest = Path(sys.argv[1]), Path(sys.argv[2])
keep: set[Path] = set()


def add(p: Path) -> None:
	"""Add a path, following symlink chains so both links and targets are kept."""
	while True:
		if not (p.exists() or p.is_symlink()) or p in keep:
			return
		keep.add(p)
		if not p.is_symlink():
			return
		target = Path(os.readlink(p))
		p = target if target.is_absolute() else (p.parent / target)
		p = Path(os.path.normpath(p))


def add_tree(root: Path, skip: set[str] = frozenset()) -> None:  # type: ignore[assignment]
	for dirpath, dirnames, filenames in os.walk(root):
		dirnames[:] = [d for d in dirnames if d not in skip]
		for name in filenames:
			add(Path(dirpath) / name)


# 1. Everything the traced workload opened inside the env (modules are added whole below).
for path in sorted(set(re.findall(r'"(/opt/conda/[^"]+)"', trace_log.read_text()))):
	p = Path(path)
	if p.is_file() and not path.startswith(("/opt/conda/Mod/", "/opt/conda/pkgs/")):
		add(p)

# 2. Interpreter, standard library (minus GUI/tests/static lib), certificates.
for name in ("python", "python3", PYVER):
	add(CONDA / "bin" / name)
add_tree(CONDA / "lib" / PYVER, STDLIB_SKIP)
for p in (CONDA / "lib" / PYVER / "lib-dynload").glob("_tkinter*"):
	keep.discard(p)
site = CONDA / "lib" / PYVER / "site-packages"
for p in site.glob("*.pth"):
	add(p)
add(site / "freecad")
add_tree(CONDA / "ssl")

# 3. FreeCAD: selected modules, their native libraries, Python package, material library; all of OpenCASCADE.
for mod in KEEP_MODS:
	add_tree(CONDA / "Mod" / mod)
add_tree(CONDA / "Ext" / "freecad")
add_tree(CONDA / "share" / "Mod" / "Material")
for name in KEEP_MOD_LIBS:
	add(CONDA / "lib" / f"{name}.so")
OCC_SKIP = ("TKIVtk", "TKOpenGl", "TKD3DHost")  # VTK bridge and GPU renderers: never used headless
for p in (CONDA / "lib").glob("libTK*.so*"):
	if not p.name.startswith(tuple(f"lib{n}" for n in OCC_SKIP)):
		add(p)
for p in (CONDA / "lib").glob("libFreeCAD*.so*"):
	if "Gui" not in p.name:
		add(p)

# 4. Shared-library closure.
pending = [p for p in keep if p.is_file() and not p.is_symlink() and (p.suffix == ".so" or ".so." in p.name or p.parent.name == "bin")]
seen: set[Path] = set()
while pending:
	elf = pending.pop()
	if elf in seen:
		continue
	seen.add(elf)
	out = subprocess.run(["ldd", str(elf)], capture_output=True, text=True).stdout
	for line in out.splitlines():
		m = re.search(r"=> (/\S+)", line)
		if "not found" in line:
			print(f"WARNING: {elf}: {line.strip()}", file=sys.stderr)
		if not m:
			continue
		lib = Path(m.group(1))
		if str(lib).startswith(GLIBC_DIRS):
			continue  # provided by the Debian base image
		before = len(keep)
		add(lib)
		if len(keep) != before:
			pending.append(Path(os.path.realpath(lib)))

# 5. Copy, preserving symlinks.
total = 0
for p in sorted(keep):
	target = dest / p.relative_to("/")
	target.parent.mkdir(parents=True, exist_ok=True)
	if p.is_symlink():
		if not target.is_symlink():
			os.symlink(os.readlink(p), target)
	elif p.is_file():
		shutil.copy2(p, target)
		total += p.stat().st_size
print(f"slim FreeCAD runtime: {len(keep)} files, {total / 1048576:.0f} MB")
