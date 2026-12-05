"""DWSIM, FreeCAD and OpenFOAM practicals: build the task folders and check them in the real engines.

    python sims.py build   [ID ...]   tasks/<id>/ + the built reference (and starter) -> out/<id>/; alternates and traps -> work/<id>/
    python sims.py extract [ID ...]   every built file through the engine's executor image -> work/<id>/<name>/model.json
    uv run --project ../../apps/grader python sims.py grade [ID ...]
                                      the grader's own loader, facts and checks on every extracted model
    uv run --project ../../apps/grader python sims.py all [ID ...]

Each task has a spec, specs/<id>.json: "reference" (must score 100), "alternates" (other right answers, must
score 100 too), "traps" (wrong answers, each must lose the criteria it lists under "loses") and, for a task that
hands the student a broken case, "starter". The builders in lib/ run inside the executor images, so they use the
same engine versions as the grader: lib/dwsim_build.py (DWSIM Fluent API), lib/freecad_build.py (FreeCAD Python),
lib/openfoam_case.py (writes the case on the host; the image runs it). Docker images: `make grader` builds them.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
TASKS, SPECS, OUT, WORK, LIB = HERE / "tasks", HERE / "specs", HERE / "out", HERE / "work", HERE / "lib"

ENGINES = {
	"dwsim": {"ext": ".dwxmz", "image": "learning-buddy-executor-dwsim", "python": "python", "builder": "dwsim_build.py"},
	"freecad": {"ext": ".FCStd", "image": "learning-buddy-executor-freecad", "python": "/opt/conda/bin/python", "builder": "freecad_build.py"},
	"openfoam": {"ext": ".zip", "image": "learning-buddy-executor-openfoam", "python": "python3", "builder": None},
}


def engine_of(tid: str) -> str:
	return tid.split("-")[0]


def ids(args: list[str]) -> list[str]:
	every = sorted(p.stem for p in SPECS.glob("*.json"))
	unknown = [a for a in args if a not in every]
	if unknown:
		raise SystemExit(f"unknown task(s): {', '.join(unknown)}")
	return args or every


def spec(tid: str) -> dict:
	return json.loads((SPECS / f"{tid}.json").read_text())


def variants(tid: str) -> dict[str, dict]:
	"""name -> build spec: the reference, every alternate and every trap."""
	s = spec(tid)
	return {"reference": s["reference"], **s.get("alternates", {}), **{k: t["spec"] for k, t in s.get("traps", {}).items()}}


def docker(image: str, mounts: dict[Path, str], args: list[str], env: dict[str, str] | None = None) -> str:
	cmd = ["docker", "run", "--rm", "--network", "none"]
	for host, inside in mounts.items():
		cmd += ["-v", f"{host}:{inside}"]
	for k, v in (env or {}).items():
		cmd += ["-e", f"{k}={v}"]
	r = subprocess.run(cmd + ["--entrypoint", args[0], image, *args[1:]], capture_output=True, text=True, timeout=900)
	if r.returncode:
		raise RuntimeError(f"{image} {' '.join(args[1:])} failed:\n{(r.stdout + r.stderr)[-2000:]}")
	return r.stdout


def build_one(tid: str, name: str, s: dict, dest: Path) -> dict:
	"""Build one spec into dest (a file); returns what the builder printed (numbers for the statement)."""
	e = ENGINES[engine_of(tid)]
	dest.parent.mkdir(parents=True, exist_ok=True)
	if e["builder"] is None:  # OpenFOAM: the case is plain text, written here
		sys.path.insert(0, str(LIB))
		import openfoam_case

		openfoam_case.write(s, dest)
		return {}
	tmp = WORK / tid / "_build"
	tmp.mkdir(parents=True, exist_ok=True)
	(tmp / f"{name}.json").write_text(json.dumps(s))
	out = docker(e["image"], {LIB: "/sims-lib:ro", tmp: "/w"}, [e["python"], f"/sims-lib/{e['builder']}", f"/w/{name}.json", f"/w/{name}{e['ext']}"])
	shutil.move(tmp / f"{name}{e['ext']}", dest)
	return json.loads([line for line in out.splitlines() if line.startswith("{")][-1])


def build(tid: str) -> None:
	e = ENGINES[engine_of(tid)]
	folder = OUT / tid
	shutil.rmtree(folder, ignore_errors=True)
	yaml.safe_load((TASKS / tid / "question.yaml").read_text())  # the grader never reads it, but the seed append does
	shutil.copytree(TASKS / tid, folder)
	s = spec(tid)
	ref = folder / "reference"
	ref.mkdir(exist_ok=True)
	(ref / "spec.json").write_text(json.dumps(s["reference"], indent=1) + "\n")
	numbers = {}
	for name, v in variants(tid).items():
		dest = ref / f"solution{e['ext']}" if name == "reference" else WORK / tid / f"{name}{e['ext']}"
		numbers[name] = build_one(tid, name, v, dest)
	if s.get("starter"):
		build_one(tid, "starter", s["starter"], folder / "starter" / f"{s['starter']['kind']}-starter{e['ext']}")
	shutil.rmtree(WORK / tid / "_build", ignore_errors=True)
	(WORK / tid).mkdir(parents=True, exist_ok=True)
	(WORK / tid / "built.json").write_text(json.dumps(numbers, indent=1) + "\n")
	print(f"built {tid}: {json.dumps(numbers.get('reference') or {})}")


def built_file(tid: str, name: str) -> Path:
	ext = ENGINES[engine_of(tid)]["ext"]
	return OUT / tid / "reference" / f"solution{ext}" if name == "reference" else WORK / tid / f"{name}{ext}"


def extract(tid: str) -> None:
	e = ENGINES[engine_of(tid)]
	params = (yaml.safe_load((TASKS / tid / "challenge.yaml").read_text()) or {}).get("engine") or {}
	for name in variants(tid):
		src = built_file(tid, name)
		box = WORK / tid / "_run"
		shutil.rmtree(box, ignore_errors=True)
		box.mkdir(parents=True)
		shutil.copy(src, box / src.name)
		docker(e["image"], {box: "/w"}, [e["python"], "/app/executor/executor.py", "run", f"/w/{src.name}", "/w/out"], {"ENGINE_PARAMS": json.dumps(params)})
		dest = WORK / tid / name
		shutil.rmtree(dest, ignore_errors=True)
		shutil.move(box / "out", dest)
		shutil.rmtree(box, ignore_errors=True)
	print(f"extracted {tid}")


def grade(tid: str) -> bool:
	from grader_core.challenges import load_challenge
	from grader_core.evaluator import evaluate

	ch = load_challenge(OUT / tid)
	s = spec(tid)
	ok = True
	lines = []
	for name in variants(tid):
		model = json.loads((WORK / tid / name / "model.json").read_text())
		rep = evaluate(ch.definition, model, challenge_files=ch)
		lost = {c.id for c in rep.criteria if c.awarded_marks < c.max_marks}
		if name in s.get("traps", {}):
			want = set(s["traps"][name]["loses"])
			good = want <= lost and rep.obtained_marks < rep.total_marks
			note = f"loses {', '.join(sorted(lost))}" + ("" if want <= lost else f" (should also lose {', '.join(sorted(want - lost))})")
		else:
			good = rep.obtained_marks == rep.total_marks
			note = "; ".join(f"{c.id}: {c.explanation}" for c in rep.criteria if c.id in lost)
		ok &= good
		lines.append(f"   {'ok  ' if good else 'FAIL'} {name:<18} {rep.obtained_marks:>3}/{rep.total_marks}  {note}")
	print(f"{'ok  ' if ok else 'FAIL'} {tid}\n" + "\n".join(lines))
	return ok


def main() -> None:
	if len(sys.argv) < 2 or sys.argv[1] not in ("build", "extract", "grade", "all"):
		raise SystemExit(__doc__)
	cmd, todo = sys.argv[1], ids(sys.argv[2:])
	jobs = int(os.environ.get("SIMS_JOBS", "4"))  # parallel docker runs; OpenFOAM cases need disk space in Docker's VM
	if cmd in ("build", "all"):
		with ThreadPoolExecutor(jobs) as pool:
			list(pool.map(build, todo))
	if cmd in ("extract", "all"):
		with ThreadPoolExecutor(jobs) as pool:
			list(pool.map(extract, todo))
	if cmd in ("grade", "all"):
		results = [grade(t) for t in todo]
		print(f"\n{sum(results)} of {len(results)} tasks pass")
		raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
	main()
