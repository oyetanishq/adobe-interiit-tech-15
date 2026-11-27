"""Facts for OpenFOAM cases (input: model.json from apps/executor/engines/openfoam/run.py).

Settings come from dictionaries expanded by OpenFOAM itself; results come from
the latest written time (cell centres + fields + patch fluxes). Challenge-specific
numbers (geometry, viscosity, expected boundary conditions) live in the
challenge's ``grading:`` block.
"""

from __future__ import annotations

import math
from typing import Any

from grader_core.challenges import LoadedChallenge
from grader_core.facts import register

# Ghia, Ghia & Shin (1982), Re = 100: u on the vertical centreline, v on the horizontal centreline.
GHIA_Y = [1.0, 0.9766, 0.9688, 0.9609, 0.9531, 0.8516, 0.7344, 0.6172, 0.5, 0.4531, 0.2813, 0.1719, 0.1016, 0.0703, 0.0625, 0.0547, 0.0]
GHIA_U = [1.0, 0.84123, 0.78871, 0.73722, 0.68717, 0.23151, 0.00332, -0.13641, -0.20581, -0.21090, -0.15662, -0.10150, -0.06434, -0.04775, -0.04192, -0.03717, 0.0]
GHIA_X = [1.0, 0.9688, 0.9609, 0.9531, 0.9453, 0.9063, 0.8594, 0.8047, 0.5, 0.2344, 0.2266, 0.1563, 0.0938, 0.0781, 0.0703, 0.0625, 0.0]
GHIA_V = [0.0, -0.05906, -0.07391, -0.08864, -0.10313, -0.16914, -0.22445, -0.24533, 0.05454, 0.17527, 0.17507, 0.16077, 0.12317, 0.10890, 0.10091, 0.09233, 0.0]

STEADY_TOL = 1e-5  # final initial residuals for a converged steady run
COMMON = {"case.solver", "case.laminar", "mesh.ok", "mesh.resolution_ok", "bcs.ok", "props.nu", "run.completed", "run.converged", "run.courant_ok"}


# ── helpers ──────────────────────────────────────────────────────────────────


def _num(v: Any) -> float | None:
	if isinstance(v, (int, float)) and not isinstance(v, bool):
		return float(v)
	if isinstance(v, str):  # dimensioned: "nu [0 2 -1 0 0 0 0] 1e-05"
		for tok in reversed(v.replace("[", " ").replace("]", " ").split()):
			try:
				return float(tok)
			except ValueError:
				continue
	if isinstance(v, dict) and "uniform" in v:
		return _num(v["uniform"])
	return None


def _vec(v: Any) -> list[float] | None:
	if isinstance(v, dict) and isinstance(v.get("uniform"), list):
		return [float(x) for x in v["uniform"]]
	return None


def _interp(points: list[tuple[float, float]], s: float) -> float:
	pts = sorted(points)
	if s <= pts[0][0]:
		return pts[0][1]
	for (a, fa), (b, fb) in zip(pts, pts[1:]):
		if a <= s <= b:
			return fa if b == a else fa + (fb - fa) * (s - a) / (b - a)
	return pts[-1][1]


def _fields(model: dict[str, Any]) -> tuple[list, list, list] | None:
	res = model.get("results") or {}
	f = res.get("fields") or {}
	c, u, p = f.get("C"), f.get("U"), f.get("p")
	if not (isinstance(c, list) and isinstance(u, list) and c and len(c) == len(u)):
		return None
	return c, u, p if isinstance(p, list) and len(p) == len(c) else None


def _line(c: list, values: list, along: int, at_axis: int, at: float, comp: int | None) -> list[tuple[float, float]]:
	"""Values along a grid line at coordinate ``at`` (averaging the two cell rows that straddle it)."""
	keys = sorted({round(pt[at_axis], 9) for pt in c})
	below = [k for k in keys if k <= at + 1e-12]
	above = [k for k in keys if k >= at - 1e-12]
	rows = {below[-1] if below else keys[0], above[0] if above else keys[-1]}
	acc: dict[float, list[float]] = {}
	for pt, val in zip(c, values):
		if round(pt[at_axis], 9) in rows:
			acc.setdefault(round(pt[along], 9), []).append(val[comp] if comp is not None else val)
	return sorted((k, sum(v) / len(v)) for k, v in acc.items())


def _settings_facts(model: dict[str, Any], grading: dict[str, Any], f: dict[str, Any]) -> None:
	dicts = model.get("dicts") or {}
	f["case.solver"] = model.get("solver") or None
	sim = None
	for name in ("constant/turbulenceProperties", "constant/momentumTransport"):
		d = dicts.get(name) or {}
		if d.get("simulationType"):
			sim = str(d["simulationType"])
	f["case.laminar"] = sim == "laminar" or (sim is None and f["case.solver"] == "icoFoam")
	f["case.laminar.detail"] = f"simulationType {sim}." if sim else ("icoFoam is always laminar." if f["case.solver"] == "icoFoam" else "No turbulence/momentum transport model is defined.")

	mesh = model.get("mesh") or {}
	f["mesh.ok"] = bool(mesh.get("ok"))
	f["mesh.ok.detail"] = (
		f"checkMesh: Mesh OK ({mesh.get('cells')} cells)." if f["mesh.ok"] else "checkMesh reported problems: " + ("; ".join(mesh.get("errors") or []) or "the mesh could not be checked") + "."
	)
	f["props.nu"] = _num((dicts.get("constant/transportProperties") or {}).get("nu"))
	if f["props.nu"] is None:
		f["props.nu.detail"] = "No kinematic viscosity 'nu' was found in constant/transportProperties."

	# Boundary conditions as written by OpenFOAM at the latest time (expanded), else from 0/.
	written = ((model.get("results") or {}).get("boundary")) or {}
	problems: list[str] = []
	for patch, spec in (grading.get("patches") or {}).items():
		for field in ("U", "p"):
			want = spec.get(field)
			if not want:
				continue
			bc = (written.get(field) or {}).get(patch) or (((dicts.get(f"0/{field}") or {}).get("boundaryField") or {}).get(patch))
			if not isinstance(bc, dict):
				problems.append(f"{patch}: no {field} boundary condition")
				continue
			typ = str(bc.get("type"))
			if typ not in want["types"]:
				problems.append(f"{patch}: {field} is '{typ}', expected {' or '.join(want['types'])}")
				continue
			if "value" in want and typ in want.get("value_for", want["types"]):
				got = _vec(bc.get("value")) if isinstance(want["value"], list) else _num(bc.get("value"))
				exp = want["value"]
				ok = got is not None and (
					all(abs(a - b) <= 1e-9 + 1e-6 * abs(b) for a, b in zip(got, exp)) if isinstance(exp, list) else abs(got - exp) <= 1e-9 + 1e-6 * abs(exp)
				)
				if not ok:
					problems.append(f"{patch}: {field} value is {got}, expected {exp}")
	f["bcs.ok"] = not problems
	f["bcs.ok.detail"] = ("; ".join(problems) + ".") if problems else "All boundary conditions match the specification."  # patch names are case-sensitive: no capitalising

	run = model.get("run") or {}
	fatal = run.get("fatal")
	f["run.completed"] = bool(run.get("end_reached")) and not fatal and run.get("status") == "ok"
	f["run.completed.detail"] = (
		f"{f['case.solver']} finished ({run.get('steps')} steps, {run.get('wall_s')} s)."
		if f["run.completed"]
		else ("The solver stopped with an error: " + str(fatal)[:300] if fatal else ("The solver hit the time limit." if run.get("status") == "timeout" else "The solver did not run to completion."))
	)
	final = run.get("final_residuals") or {}
	worst = max(final.values()) if final else None
	steady = grading.get("steady", True)
	if steady:
		f["run.converged"] = f["run.completed"] and (bool(run.get("converged_message")) or (worst is not None and worst < STEADY_TOL))
		f["run.converged.detail"] = (
			run.get("converged_message") or f"Final residuals: {', '.join(f'{k} {v:.1e}' for k, v in final.items())}."
			if f["run.converged"]
			else f"Not converged: final residuals {', '.join(f'{k} {v:.1e}' for k, v in final.items()) or 'unknown'} (need < {STEADY_TOL:g} or residualControl)."
		)
	else:
		f["run.converged"] = f["run.completed"]
		f["run.converged.detail"] = f["run.completed.detail"]
	co = run.get("courant_max")
	f["run.courant_ok"] = co is not None and co <= 1.0
	f["run.courant_ok.detail"] = f"Maximum Courant number {co:.3f}." if co is not None else "No Courant number in the log (steady solver)."
	if steady and co is None:
		f["run.courant_ok"] = True


# ── CFD-01: laminar channel (plane Poiseuille) ───────────────────────────────


@register("openfoam.channel", "openfoam", COMMON | {"profile.max_error_pct", "flow.dpdx_error_pct", "mass.imbalance_pct"})
def channel_facts(model: dict[str, Any], challenge: LoadedChallenge | None) -> dict[str, Any]:
	g = challenge.definition.grading if challenge else {}
	f: dict[str, Any] = {"_warnings": []}
	_settings_facts(model, g, f)
	h, nu, um, x_prof = g.get("height", 0.1), g.get("nu", 1e-5), g.get("u_mean", 0.01), g.get("profile_x", 0.9)
	umax = 1.5 * um
	dpdx_exact = -12.0 * nu * um / h**2
	for k in ("profile.max_error_pct", "flow.dpdx_error_pct", "mass.imbalance_pct"):
		f[k] = None
	data = _fields(model)
	distinct = ((model.get("mesh") or {}).get("distinct")) or {}
	ny, need = distinct.get("y"), int(g.get("min_cells_across", 20))
	f["mesh.resolution_ok"] = ny is not None and ny >= need
	f["mesh.resolution_ok.detail"] = f"{ny} cells across the channel height (need at least {need})." if ny else "The mesh could not be measured."
	if data is None:
		for k in ("profile.max_error_pct", "flow.dpdx_error_pct", "mass.imbalance_pct"):
			f[f"{k}.detail"] = "No results were written by the solver."
		return f
	c, u, p = data

	profile = _line(c, u, along=1, at_axis=0, at=x_prof, comp=0)
	exact = [(y, 6 * um * (y / h) * (1 - y / h)) for y, _ in profile]
	err = max(abs(v - e) for (_, v), (_, e) in zip(profile, exact)) / umax * 100 if profile else None
	f["profile.max_error_pct"] = err
	f["profile.max_error_pct.detail"] = f"Largest deviation from the analytical parabola at x = {x_prof} m, as % of u_max = {umax:g} m/s."
	f["_series"] = [
		{
			"name": f"Velocity profile at x = {x_prof} m",
			"x_label": "u (m/s)",
			"y_label": "y (m)",
			"series": [
				{"label": "Your solution", "points": [[v, y] for y, v in profile]},
				{"label": "Analytical (Poiseuille)", "points": [[6 * um * (y / h) * (1 - y / h), y] for y in [h * i / 40 for i in range(41)]], "style": "line"},
			],
		}
	]
	if p is not None:
		x0, x1 = g.get("fit_x", [0.6, 0.95])
		centre = [(x, v) for x, v in _line(c, p, along=0, at_axis=1, at=h / 2, comp=None) if x0 <= x <= x1]
		if len(centre) >= 3:
			mx = sum(x for x, _ in centre) / len(centre)
			mp = sum(v for _, v in centre) / len(centre)
			slope = sum((x - mx) * (v - mp) for x, v in centre) / sum((x - mx) ** 2 for x, _ in centre)
			f["flow.dpdx_error_pct"] = abs(slope / dpdx_exact - 1) * 100
			f["flow.dpdx_error_pct.detail"] = f"dp/dx = {slope:.4g} m/s² (kinematic) between x = {x0} and {x1} m; analytical {dpdx_exact:.4g}."
	flux = ((model.get("results") or {}).get("patch_flux")) or {}
	fin, fout = flux.get("inlet"), flux.get("outlet")
	if isinstance(fin, (int, float)) and isinstance(fout, (int, float)) and fin:
		f["mass.imbalance_pct"] = abs(fin + fout) / abs(fin) * 100
		f["mass.imbalance_pct.detail"] = f"Inlet flux {fin:.4g} m³/s, outlet flux {fout:.4g} m³/s."
	else:
		f["mass.imbalance_pct.detail"] = "Inlet/outlet fluxes were not found (patches must be named inlet and outlet)."
	return f


# ── CFD-02: lid-driven cavity vs Ghia et al. (1982) ──────────────────────────


@register("openfoam.cavity", "openfoam", COMMON | {"ghia.u_rms", "ghia.v_rms"})
def cavity_facts(model: dict[str, Any], challenge: LoadedChallenge | None) -> dict[str, Any]:
	g = challenge.definition.grading if challenge else {}
	f: dict[str, Any] = {"_warnings": []}
	_settings_facts(model, g, f)
	size, lid = g.get("size", 0.1), g.get("lid_speed", 1.0)
	f["ghia.u_rms"] = f["ghia.v_rms"] = None
	distinct = ((model.get("mesh") or {}).get("distinct")) or {}
	nx, ny, need = distinct.get("x"), distinct.get("y"), int(g.get("min_cells_per_side", 40))
	f["mesh.resolution_ok"] = bool(nx and ny and nx >= need and ny >= need)
	f["mesh.resolution_ok.detail"] = f"{nx} × {ny} cells (need at least {need} × {need})." if nx and ny else "The mesh could not be measured."
	data = _fields(model)
	if data is None:
		f["ghia.u_rms.detail"] = f["ghia.v_rms.detail"] = "No results were written by the solver."
		return f
	c, u, _ = data

	ucl = [(y / size, v / lid) for y, v in _line(c, u, along=1, at_axis=0, at=size / 2, comp=0)] + [(0.0, 0.0), (1.0, 1.0)]
	vcl = [(x / size, v / lid) for x, v in _line(c, u, along=0, at_axis=1, at=size / 2, comp=1)] + [(0.0, 0.0), (1.0, 0.0)]
	du = [_interp(ucl, y) - ref for y, ref in zip(GHIA_Y, GHIA_U)]
	dv = [_interp(vcl, x) - ref for x, ref in zip(GHIA_X, GHIA_V)]
	f["ghia.u_rms"] = math.sqrt(sum(d * d for d in du) / len(du))
	f["ghia.v_rms"] = math.sqrt(sum(d * d for d in dv) / len(dv))
	f["ghia.u_rms.detail"] = f"RMS difference from Ghia et al. (1982) at 17 points on the vertical centreline (u/U_lid); worst {max(map(abs, du)):.3f}."
	f["ghia.v_rms.detail"] = f"RMS difference from Ghia et al. (1982) at 17 points on the horizontal centreline (v/U_lid); worst {max(map(abs, dv)):.3f}."
	f["_series"] = [
		{
			"name": "u on the vertical centreline (x = L/2)",
			"x_label": "u / U_lid",
			"y_label": "y / L",
			"series": [{"label": "Your solution", "points": [[v, y] for y, v in sorted(ucl)], "style": "line"}, {"label": "Ghia et al. (1982)", "points": [[v, y] for y, v in zip(GHIA_Y, GHIA_U)], "style": "points"}],
		},
		{
			"name": "v on the horizontal centreline (y = L/2)",
			"x_label": "x / L",
			"y_label": "v / U_lid",
			"series": [{"label": "Your solution", "points": [[x, v] for x, v in sorted(vcl)], "style": "line"}, {"label": "Ghia et al. (1982)", "points": [[x, v] for x, v in zip(GHIA_X, GHIA_V)], "style": "points"}],
		},
	]
	return f
