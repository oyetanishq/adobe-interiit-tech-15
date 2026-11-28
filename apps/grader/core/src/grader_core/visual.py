"""Visual payloads for the results page (PRD §7.5 visual feedback)."""

from __future__ import annotations

from typing import Any

from grader_core.facts.dwsim import UNIT_OP_TYPES, stream_view


def _r(x: Any, n: int = 4) -> Any:
	return round(x, n) if isinstance(x, float) else x


def build_visual(challenge: Any, model: dict[str, Any], preview_url: str | None) -> dict[str, Any] | None:
	"""Pick the results-page visual for the challenge's software."""
	software = challenge.definition.software
	if software == "freecad":
		return cad_visual(preview_url)
	if software == "dwsim":
		return flowsheet_visual(model)
	if software == "code":
		return tests_visual(challenge, model)
	if software == "sql":
		return sql_visual(challenge, model)
	if software == "notebook":
		return notebook_visual(model)
	if software == "openfoam":
		return cfd_visual(challenge, model)
	return None


def cfd_visual(challenge: Any, model: dict[str, Any]) -> dict[str, Any]:
	"""Mesh stats, residual history and solution-vs-reference profiles."""
	from grader_core.facts import FACTS

	facts = FACTS[challenge.definition.facts](model, challenge)
	mesh = model.get("mesh") or {}
	run = model.get("run") or {}
	return {
		"kind": "cfd",
		"solver": model.get("solver"),
		"version": model.get("app_version"),
		"mesh": {k: mesh.get(k) for k in ("cells", "ok", "max_non_orthogonality", "max_skewness", "max_aspect_ratio")} | {"patches": mesh.get("patches") or {}},
		"run": {
			"completed": facts.get("run.completed"),
			"converged": facts.get("run.converged"),
			"steps": run.get("steps"),
			"wall_s": run.get("wall_s"),
			"courant_max": run.get("courant_max"),
			"final_residuals": run.get("final_residuals") or {},
			"message": run.get("converged_message") or (str(run.get("fatal"))[:600] if run.get("fatal") else None),
		},
		"residuals": run.get("residual_history") or {},
		"profiles": facts.get("_series") or [],
	}


def tests_visual(challenge: Any, model: dict[str, Any]) -> dict[str, Any]:
	"""Compiler output + per-test verdicts. Hidden tests show only the verdict and time."""
	from grader_core.facts.code import judge_all, language

	cap = 2000
	tests = []
	for v in judge_all(challenge, model):
		entry: dict[str, Any] = {"id": v.case.id, "group": v.case.group, "verdict": v.verdict, "time_ms": v.time_ms, "visible": v.case.visible}
		if v.case.visible:
			entry.update(input=v.case.input_path.read_text()[:cap], expected=v.case.output_path.read_text()[:cap], actual=v.actual[:cap], note=v.note or None)
		tests.append(entry)
	return {
		"kind": "tests",
		"language": language(model),
		"compiler": {
			"compiled": bool(model.get("compiled")),
			"version": model.get("app_version"),
			"warnings": int(model.get("warnings") or 0),
			"diagnostics": str(model.get("diagnostics") or "")[:6000],
		},
		"tests": tests,
	}


def sql_visual(challenge: Any, model: dict[str, Any]) -> dict[str, Any]:
	"""Per dataset: the verdict. For the sample dataset also the student's rows and the expected rows;
	hidden datasets show only whether they matched."""
	from grader_core.facts.sql import STATUS_TEXT, judge
	from grader_core.facts.tables import read_csv

	cap = 50
	datasets = []
	for group, run, cmp in judge(challenge, model):
		entry: dict[str, Any] = {"group": group, "visible": group == "sample", "time_ms": run.get("time_ms")}
		if cmp is None:
			entry.update(verdict="error", note=STATUS_TEXT.get(run.get("status"), "not run"))
		else:
			entry.update(verdict="accepted" if cmp.columns_match and cmp.rows_match else "wrong_answer", rows=cmp.actual_rows)
		if group == "sample":
			expected = read_csv(challenge.expected_table(group))
			entry["expected"] = {"columns": expected.columns, "rows": expected.rows[:cap], "total": len(expected.rows)}
			if cmp is not None:
				entry["actual"] = {"columns": run.get("columns") or [], "rows": (run.get("rows") or [])[:cap], "total": cmp.actual_rows}
				entry["note"] = cmp.note or None
			else:
				entry["error"] = str(run.get("error") or "")[:2000] or None
		datasets.append(entry)
	return {"kind": "sql", "engine": model.get("app_version"), "datasets": datasets}


def notebook_visual(model: dict[str, Any]) -> dict[str, Any]:
	"""Each cell's output, result, error and charts, as Jupyter would show them. No expected values."""
	cells = []
	for c in model.get("cells") or []:
		if not isinstance(c, dict):
			continue
		images = [i for i in c.get("images") or [] if isinstance(i, str) and i.startswith("data:image/png;base64,")][:3]
		cells.append(
			{
				"index": c.get("index"),
				"status": c.get("status"),
				"output": str(c.get("output") or "")[:6000],
				"result": str(c.get("result") or "")[:6000] or None,
				"error": str(c.get("error") or "")[:4000] or None,
				"images": images,
			}
		)
	return {"kind": "notebook", "version": model.get("app_version"), "completed": bool(model.get("completed")), "cells": cells}


def cad_visual(preview_url: str | None) -> dict[str, Any]:
	return {"kind": "cad", "preview_url": preview_url}


def flowsheet_visual(model: dict[str, Any]) -> dict[str, Any]:
	objects = model.get("objects", [])
	ids = {o["id"] for o in objects}
	nodes, edges, streams, unit_ops = [], [], [], []
	for o in objects:
		kind = o.get("kind")
		subtype = UNIT_OP_TYPES.get(o.get("class", ""), (o.get("class") or "").lower()) if kind == "unit_op" else None
		nodes.append({"id": o["id"], "label": o.get("tag"), "type": "unit_op" if kind == "unit_op" else kind, "subtype": subtype, "x": o.get("x") or 0, "y": o.get("y") or 0})
		if kind == "unit_op":
			for sid in o.get("inlets", []):
				if sid and sid in ids:
					edges.append({"id": f"{sid}->{o['id']}", "source": sid, "target": o["id"]})
			for sid in o.get("outlets", []):
				if sid and sid in ids:
					edges.append({"id": f"{o['id']}->{sid}", "source": o["id"], "target": sid})
			unit_ops.append({"tag": o.get("tag"), "type": subtype, "details": _unit_op_details(o)})
		elif kind == "material_stream":
			v = stream_view(o)
			streams.append(
				{
					"tag": o.get("tag"),
					"temperature_c": _r(v.get("temperature_c")),
					"pressure_kpa": _r(v.get("pressure_kpa")),
					"mass_flow_kg_h": _r(v.get("mass_flow_kg_h")),
					"molar_flow_kmol_h": _r(v.get("molar_flow_kmol_h")),
					"vapor_fraction": _r(v.get("vapor_fraction")),
					"composition": {k: _r(x, 5) for k, x in (o.get("props", {}).get("mole_fractions") or {}).items()},
				}
			)
	if _needs_layout(nodes):
		_layered_layout(nodes, edges)
	return {"kind": "flowsheet", "nodes": nodes, "edges": edges, "streams": streams, "unit_ops": unit_ops}


def _needs_layout(nodes: list[dict[str, Any]]) -> bool:
	"""Use the student's own layout unless positions are missing or collide."""
	seen = set()
	for n in nodes:
		key = (round(float(n["x"] or 0) / 20), round(float(n["y"] or 0) / 20))
		if key in seen:
			return True
		seen.add(key)
	return False


def _layered_layout(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> None:
	"""Simple left-to-right layering by longest path from the feeds."""
	depth = {n["id"]: 0 for n in nodes}
	for _ in range(len(nodes)):
		changed = False
		for e in edges:
			if depth[e["target"]] < depth[e["source"]] + 1 <= len(nodes):
				depth[e["target"]] = depth[e["source"]] + 1
				changed = True
		if not changed:
			break
	rows: dict[int, int] = {}
	for n in nodes:
		d = depth[n["id"]]
		n["x"], n["y"] = 60 + d * 140, 60 + rows.get(d, 0) * 90
		rows[d] = rows.get(d, 0) + 1


def _unit_op_details(o: dict[str, Any]) -> dict[str, Any]:
	p = o.get("props", {})
	cls = o.get("class")
	if cls in ("Heater", "Cooler"):
		out: dict[str, Any] = {"Calculation mode": p.get("calc_mode")}
		if p.get("outlet_temperature_k") is not None:
			out["Outlet temperature spec (°C)"] = _r(p["outlet_temperature_k"] - 273.15, 3)
		if p.get("heat_added_kw") is not None:
			out["Heat duty (kW)"] = _r(p["heat_added_kw"], 3)
		if p.get("pressure_drop_pa") is not None:
			out["Pressure drop (kPa)"] = _r(p["pressure_drop_pa"] / 1000.0, 3)
		return out
	if cls == "Vessel":
		out = {"Temperature override": bool(p.get("override_temperature")), "Pressure override": bool(p.get("override_pressure"))}
		if p.get("override_temperature") and p.get("flash_temperature_k") is not None:
			out["Flash temperature (°C)"] = _r(p["flash_temperature_k"] - 273.15, 3)
		if p.get("override_pressure") and p.get("flash_pressure_pa") is not None:
			out["Flash pressure (kPa)"] = _r(p["flash_pressure_pa"] / 1000.0, 3)
		return out
	if cls == "Mixer":
		return {"Outlet pressure": p.get("pressure_behavior")}
	return {}
