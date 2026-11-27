"""OpenFOAM engine harness: run a student's case and report settings, mesh, solver log and fields.

    run.py <case.zip> <out_dir> <params.json>

Runs as root inside the network-less executor. Every OpenFOAM program runs as
$SANDBOX_USER via sandbox.run, inside a case folder that only contains
allow-listed text files extracted here (no symlinks, no archives inside, size
capped). Defence in depth on top of upload validation: the image sets
``allowSystemOperations 0`` and has no compiler, solvers run with
``-noFunctionObjects`` and must be on the allow-list, and the cell count is capped
before the solver starts.

params: {"solvers": [...], "max_cells": 50000, "fields": ["U", "p"]}
"""

import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox  # noqa: E402
from foamio import parse_dict, read_internal_field, read_patch_values  # noqa: E402

FOAM_BASHRC = os.environ.get("FOAM_BASHRC", "/usr/lib/openfoam/openfoam2606/etc/bashrc")
MAX_FILE = 20 * 1024 * 1024
MAX_TOTAL = 100 * 1024 * 1024
DICT_FILES = [
	"system/controlDict",
	"system/fvSchemes",
	"system/fvSolution",
	"constant/transportProperties",
	"constant/turbulenceProperties",
	"constant/momentumTransport",
	"constant/physicalProperties",
	"0/U",
	"0/p",
]
SOLVE_LINE = re.compile(r"Solving for (\w+), Initial residual = ([-+0-9.eE]+), Final residual = ([-+0-9.eE]+), No Iterations (\d+)")
TIME_LINE = re.compile(r"^Time = ([-+0-9.eE]+)\s*$", re.M)
COURANT = re.compile(r"Courant Number mean: ([-+0-9.eE]+) max: ([-+0-9.eE]+)")
CONVERGED = re.compile(r"(\w+) solution converged in (\d+) iterations")


def allowed_case_path(rel: PurePosixPath) -> bool:
	"""0/<file>, constant/<file>, constant/polyMesh/<file>, system/<file>; nothing else."""
	parts = rel.parts
	if any(p in ("..", "") or p.startswith(".") for p in parts):
		return False
	if len(parts) == 2 and parts[0] in ("0", "constant", "system"):
		return True
	return len(parts) == 3 and parts[:2] == ("constant", "polyMesh")


def extract_case(archive: Path, case: Path) -> list[str]:
	with zipfile.ZipFile(archive) as z:
		roots = {PurePosixPath(n).parent.parent for n in z.namelist() if PurePosixPath(n).as_posix().endswith("system/controlDict")}
		if len(roots) != 1:
			raise ValueError("The archive must contain exactly one case (a folder with system/controlDict).")
		root = roots.pop()
		total, kept = 0, []
		for info in z.infolist():
			if info.is_dir():
				continue
			try:
				rel = PurePosixPath(info.filename).relative_to(root)
			except ValueError:
				continue
			if not allowed_case_path(rel) or stat.S_ISLNK(info.external_attr >> 16):
				continue  # results, logs, processor dirs, symlinks… are ignored
			if info.file_size > MAX_FILE:
				raise ValueError(f"{rel} is larger than {MAX_FILE // 2**20} MB.")
			total += info.file_size
			if total > MAX_TOTAL:
				raise ValueError("The case is too large.")
			data = z.read(info)
			if b"\0" in data:
				raise ValueError(f"{rel} is not a text file.")
			dest = case / rel
			dest.parent.mkdir(parents=True, exist_ok=True)
			dest.write_bytes(data)
			kept.append(rel.as_posix())
	return sorted(kept)


def foam_env(home: Path) -> dict[str, str]:
	# Serial runs only: the "dummy" Pstream needs no MPI (and none is installed in the slim image).
	out = subprocess.run(["bash", "-c", f"source {FOAM_BASHRC} WM_MPLIB=dummy > /dev/null 2>&1; env -0"], capture_output=True, timeout=60).stdout
	env = dict(item.split("=", 1) for item in out.decode().split("\0") if "=" in item)
	keep = {k: v for k, v in env.items() if k.startswith(("WM_", "FOAM_")) or k in ("PATH", "LD_LIBRARY_PATH", "MPI_ARCH_PATH", "OPAL_PREFIX")}
	keep.update(HOME=str(home), TMPDIR=str(home), LANG="C.UTF-8", FOAM_SIGFPE="true", OMPI_MCA_plm="isolated")
	return keep


class Runner:
	def __init__(self, case: Path, caps: Path, env: dict[str, str], user: str | None, deadline_s: float):
		self.case, self.caps, self.env, self.user = case, caps, env, user
		self.remaining = deadline_s

	def __call__(self, name: str, args: list[str], timeout: float = 60, memory_mb: int = 3072) -> sandbox.RunResult:
		timeout = max(1.0, min(timeout, self.remaining))
		res = sandbox.run(
			args,
			cwd=self.case,
			env=self.env,
			user=self.user,
			limits=sandbox.Limits(timeout_s=timeout, memory_mb=memory_mb, file_mb=512, nproc=64),
			capture_dir=self.caps / name,
			stdout_cap=8 * 1024 * 1024,
		)
		self.remaining -= res.wall_s
		return res


def parse_check_mesh(text: str) -> dict:
	def num(pattern: str):
		m = re.search(pattern, text, re.M)
		return float(m.group(1)) if m else None

	failed = re.search(r"Failed (\d+) mesh checks", text)
	return {
		"ok": "Mesh OK." in text,
		"failed_checks": int(failed.group(1)) if failed else 0,
		"cells": int(num(r"^\s+cells:\s+(\d+)") or 0) if re.search(r"^\s+cells:", text, re.M) else None,
		"points": int(num(r"^\s+points:\s+(\d+)") or 0) if re.search(r"^\s+points:", text, re.M) else None,
		"max_non_orthogonality": num(r"Mesh non-orthogonality Max: ([-+0-9.eE]+)"),
		"max_skewness": num(r"Max skewness = ([-+0-9.eE]+)"),
		"max_aspect_ratio": num(r"Max aspect ratio = ([-+0-9.eE]+)"),
		"errors": [ln.strip() for ln in text.splitlines() if ln.strip().startswith("***")][:10],
	}


def read_boundary(case: Path) -> dict:
	"""Patch names, types and face counts from constant/polyMesh/boundary."""
	f = case / "constant" / "polyMesh" / "boundary"
	if not f.is_file():
		return {}
	text = f.read_text()
	out = {}
	for m in re.finditer(r"(\w+)\s*\{([^{}]*)\}", text[text.find("(") :]):
		body = m.group(2)
		t = re.search(r"\btype\s+(\w+)\s*;", body)
		n = re.search(r"\bnFaces\s+(\d+)\s*;", body)
		out[m.group(1)] = {"type": t.group(1) if t else None, "faces": int(n.group(1)) if n else None}
	return out


def parse_solver_log(text: str) -> dict:
	history: dict[str, list[list[float]]] = {}
	step = 0
	final: dict[str, float] = {}
	seen_in_step: set[str] = set()
	courant_max = 0.0
	for line in text.splitlines():
		if TIME_LINE.match(line):
			step += 1
			seen_in_step = set()
			continue
		m = SOLVE_LINE.search(line)
		if m and m.group(1) not in seen_in_step:  # first (initial) residual per field and step
			field = m.group(1)
			seen_in_step.add(field)
			r = float(m.group(2))
			history.setdefault(field, []).append([step, r])
			final[field] = r
			continue
		c = COURANT.search(line)
		if c:
			courant_max = max(courant_max, float(c.group(2)))
	converged = CONVERGED.search(text)
	for field, pts in history.items():  # keep at most ~300 points per field
		if len(pts) > 300:
			k = len(pts) / 300
			history[field] = [pts[int(i * k)] for i in range(300)] + [pts[-1]]
	fatal = re.search(r"--> FOAM FATAL.*?(?=\n\n|\Z)", text, re.S)
	return {
		"steps": step,
		"end_reached": bool(re.search(r"^End\s*$", text, re.M)),
		"converged_message": converged.group(0) if converged else None,
		"iterations": int(converged.group(2)) if converged else step,
		"final_residuals": final,
		"residual_history": history,
		"courant_max": courant_max or None,
		"fatal": fatal.group(0)[:1500] if fatal else None,
	}


def latest_time(case: Path) -> str | None:
	times = []
	for d in case.iterdir():
		if d.is_dir() and not d.is_symlink():
			try:
				t = float(d.name)
			except ValueError:
				continue
			if t > 0:
				times.append((t, d.name))
	return max(times)[1] if times else None


def boundary_info(field_file: Path) -> dict:
	try:
		text = field_file.read_text()
		i = text.find("boundaryField")
		bf = parse_dict(text[i:]).get("boundaryField", {}) if i >= 0 else {}
		return {p: {k: v for k, v in d.items() if k in ("type", "value", "inletValue", "uniformValue")} for p, d in bf.items() if isinstance(d, dict)}
	except Exception:
		return {}


def main(archive: str, out_dir: str, params_path: str) -> None:
	params = json.loads(Path(params_path).read_text())
	out = Path(out_dir)
	work = out.parent
	user = os.environ.get("SANDBOX_USER") if os.geteuid() == 0 else None
	owner = sandbox.user_ids(user)
	caps = work / "caps"
	caps.mkdir(mode=0o700, exist_ok=True)
	case = work / "case"
	case.mkdir(exist_ok=True)
	model: dict = {"application": "openfoam", "app_version": "v2606"}

	def finish() -> None:
		(out / "model.json").write_text(json.dumps(model))

	try:
		model["case_files"] = extract_case(Path(archive), case)
	except (ValueError, zipfile.BadZipFile) as e:
		model["fatal"] = {"code": "invalid_file", "message": str(e)}
		return finish()
	if owner:
		for dirpath, dirnames, filenames in os.walk(case):
			for name in [dirpath, *(os.path.join(dirpath, n) for n in dirnames + filenames)]:
				os.lchown(name, *owner)

	env = foam_env(work / "home")
	(work / "home").mkdir(exist_ok=True)
	if owner:
		os.chown(work / "home", *owner)
	model["app_version"] = env.get("WM_PROJECT_VERSION", "v2606")
	run = Runner(case, caps, env, user, deadline_s=float(params.get("time_budget_s", 170)))

	# 1. Settings, expanded by OpenFOAM's own parser (macros, #include of case files).
	dicts: dict = {}
	for rel in DICT_FILES:
		if not (case / rel).is_file():
			continue
		res = run(f"dict-{rel.replace('/', '-')}", ["foamDictionary", "-expand", rel], timeout=30)
		text = res.stdout.decode(errors="replace")
		try:
			parsed = parse_dict(text[text.find("FoamFile") :] if "FoamFile" in text else text) if res.status == "ok" else {}
		except Exception:
			parsed = {}
		parsed.pop("FoamFile", None)
		if rel.startswith("0/"):
			parsed = {k: parsed.get(k) for k in ("dimensions", "internalField", "boundaryField")}
		dicts[rel] = parsed if res.status == "ok" else {"_error": res.stderr.decode(errors="replace")[-400:]}
	model["dicts"] = dicts
	solver = str((dicts.get("system/controlDict") or {}).get("application") or "")
	model["solver"] = solver
	allowed = params.get("solvers") or ["icoFoam", "simpleFoam", "pimpleFoam"]
	if solver not in allowed:
		model["fatal"] = {"code": "rejected", "message": f"Solver '{solver or 'none'}' is not allowed; use one of: {', '.join(allowed)}."}
		return finish()

	# 2. Mesh.
	if (case / "system" / "blockMeshDict").is_file():
		res = run("blockMesh", ["blockMesh"], timeout=60)
		model["blockmesh"] = {"status": res.status, "log_tail": res.stdout.decode(errors="replace")[-1500:]}
	res = run("checkMesh", ["checkMesh"], timeout=60)
	mesh = parse_check_mesh(res.stdout.decode(errors="replace"))
	mesh["patches"] = read_boundary(case)
	model["mesh"] = mesh
	# Cells per direction from the mesh itself (independent of whether the solver succeeds).
	if mesh.get("cells"):
		run("cellCentres0", ["postProcess", "-func", "writeCellCentres", "-time", "0"], timeout=60)
		try:
			centres = read_internal_field(case / "0" / "C")
			if isinstance(centres, list):
				mesh["distinct"] = {axis: len({round(c[i], 9) for c in centres}) for i, axis in enumerate("xyz")}
		except Exception:
			pass
		for name in ("C", "Cx", "Cy", "Cz"):
			(case / "0" / name).unlink(missing_ok=True)
	max_cells = int(params.get("max_cells", 50000))
	if not mesh.get("cells"):
		model["run"] = {"status": "not_run", "reason": "The mesh could not be created or read."}
		return finish()
	if mesh["cells"] > max_cells:
		model["fatal"] = {"code": "rejected", "message": f"The mesh has {mesh['cells']} cells; the limit for this challenge is {max_cells}."}
		return finish()

	# 3. Solver (student function objects disabled).
	res = run("solver", [solver, "-noFunctionObjects"], timeout=run.remaining)
	log = res.stdout.decode(errors="replace") + res.stderr.decode(errors="replace")
	info = parse_solver_log(log)
	info.update(status=res.status, wall_s=res.wall_s, cpu_s=res.cpu_s, exit_code=res.exit_code, log_tail=log[-2000:])
	model["run"] = info

	# 4. Results at the latest written time.
	t = latest_time(case)
	if t is None:
		model["results"] = None
		return finish()
	run("cellCentres", ["postProcess", "-func", "writeCellCentres", "-time", t], timeout=60)
	tdir = case / t
	fields = {}
	for name in ["C", *params.get("fields", ["U", "p"])]:
		if (tdir / name).is_file():
			try:
				fields[name] = read_internal_field(tdir / name)
			except Exception:
				fields[name] = None
	fluxes = {}
	if (tdir / "phi").is_file():
		for patch in mesh["patches"]:
			vals = read_patch_values(tdir / "phi", patch)
			fluxes[patch] = sum(vals) if isinstance(vals, list) else vals
	model["results"] = {
		"time": t,
		"fields": fields,
		"patch_flux": fluxes,
		"boundary": {name: boundary_info(tdir / name) for name in ("U", "p") if (tdir / name).is_file()},
	}
	finish()


if __name__ == "__main__":
	if len(sys.argv) != 4:
		print("usage: run.py <case.zip> <out_dir> <params.json>", file=sys.stderr)
		sys.exit(2)
	main(*sys.argv[1:])
