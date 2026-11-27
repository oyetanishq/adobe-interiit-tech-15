"""Facts for FreeCAD models.

Input: the normalized model written by ``apps/worker/extractors/freecad/extract.py``
(millimetres). Geometry checks are translation-independent; the bracket also
accepts any axis-aligned orientation and mirror image.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from grader_core.facts import register, sentence

Vec = tuple[float, float, float]

LIN_TOL = 1e-3  # mm, for grouping faces
ANG_TOL = 1e-4  # radians-ish, for parallel tests

SKETCH_BASED_ADDITIVE = {
	"PartDesign::Pad",
	"PartDesign::Revolution",
	"PartDesign::AdditiveLoft",
	"PartDesign::AdditivePipe",
	"PartDesign::AdditiveHelix",
}
ALLOWED_BODY_FEATURES = SKETCH_BASED_ADDITIVE | {
	"PartDesign::Pocket",
	"PartDesign::Groove",
	"PartDesign::Hole",
	"PartDesign::Fillet",
	"PartDesign::Chamfer",
	"PartDesign::Draft",
	"PartDesign::Thickness",
	"PartDesign::Mirrored",
	"PartDesign::LinearPattern",
	"PartDesign::PolarPattern",
	"PartDesign::MultiTransform",
	"PartDesign::SubtractiveLoft",
	"PartDesign::SubtractivePipe",
	"PartDesign::SubtractiveHelix",
}
AUXILIARY = {
	"Sketcher::SketchObject",
	"PartDesign::Plane",
	"PartDesign::Line",
	"PartDesign::Point",
	"PartDesign::CoordinateSystem",
	"PartDesign::ShapeBinder",
	"PartDesign::SubShapeBinder",
	"App::Origin",
	"App::Line",
	"App::Plane",
	"App::Point",
	"App::LocalCoordinateSystem",
}


# ── vector helpers ───────────────────────────────────────────────────────────


def v(a: Any) -> Vec:
	return (float(a[0]), float(a[1]), float(a[2]))


def sub(a: Vec, b: Vec) -> Vec:
	return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a: Vec, b: Vec) -> float:
	return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec, b: Vec) -> Vec:
	return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Vec) -> float:
	return math.sqrt(dot(a, a))


def unit(a: Vec) -> Vec:
	n = norm(a)
	return (a[0] / n, a[1] / n, a[2] / n) if n else (0.0, 0.0, 0.0)


def parallel(a: Vec, b: Vec) -> bool:
	return norm(cross(unit(a), unit(b))) < 1e-3


def dist_point_line(p: Vec, origin: Vec, direction: Vec) -> float:
	return norm(cross(sub(p, origin), unit(direction)))


# ── cylinders ────────────────────────────────────────────────────────────────


@dataclass
class Cyl:
	radius: float
	axis: Vec
	center: Vec  # a point on the axis
	convex: bool  # True: outer surface (boss/shaft); False: hole/bore
	span: tuple[float, float] | None
	area: float

	@property
	def diameter(self) -> float:
		return 2.0 * self.radius

	def same_axis(self, other: "Cyl", tol: float = 0.01) -> bool:
		return parallel(self.axis, other.axis) and dist_point_line(other.center, self.center, self.axis) < tol


def cylinder_groups(faces: list[dict[str, Any]]) -> list[Cyl]:
	"""Merge cylindrical faces that belong to one feature (same radius, axis and side)."""
	groups: list[Cyl] = []
	for fc in faces:
		if fc.get("surface") != "Cylinder":
			continue
		c = Cyl(
			radius=float(fc["radius"]),
			axis=unit(v(fc["axis"])),
			center=v(fc["center"]),
			convex=bool(fc.get("convex", True)),
			span=tuple(fc["span"]) if fc.get("span") else None,  # type: ignore[arg-type]
			area=float(fc.get("area", 0.0)),
		)
		for g in groups:
			if g.convex == c.convex and abs(g.radius - c.radius) < LIN_TOL * 10 and g.same_axis(c):
				g.area += c.area
				if g.span and c.span:
					g.span = (min(g.span[0], c.span[0]), max(g.span[1], c.span[1]))
				break
		else:
			groups.append(c)
	return groups


def extent_along(points: list[Vec], axis: Vec) -> float | None:
	if not points:
		return None
	proj = [dot(p, unit(axis)) for p in points]
	return max(proj) - min(proj)


def _points(solid: dict[str, Any]) -> list[Vec]:
	pts = [v(p) for p in solid.get("vertices", [])]
	bb = solid.get("bbox")
	if bb:  # bbox corners make extents robust when vertices are sparse
		xs, ys, zs = (bb[0], bb[3]), (bb[1], bb[4]), (bb[2], bb[5])
		pts += [(x, y, z) for x in xs for y in ys for z in zs]
	return pts


# ── shared facts ─────────────────────────────────────────────────────────────


def _base(model: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
	f: dict[str, Any] = {"_warnings": list(model.get("warnings", []))}
	solid = model.get("solid")
	if not solid:
		f["solid.valid"] = False
		f["solid.valid.detail"] = "No solid geometry was found in the document."
		f["solid.volume_mm3"] = None
	else:
		problems = []
		if solid.get("count", 0) != 1:
			problems.append(f"the model contains {solid.get('count', 0)} solids, expected exactly 1")
		if not solid.get("valid", False):
			problems.append("the shape fails the geometry kernel's validity check")
		if solid.get("closed") is False:
			problems.append("the shape is not closed")
		f["solid.valid"] = not problems
		f["solid.valid.detail"] = sentence(problems) if problems else "Exactly one closed, valid solid."
		f["solid.volume_mm3"] = solid.get("volume")
	_feature_facts(model, f)
	_sketch_facts(model, f)
	return f, solid


def _feature_facts(model: dict[str, Any], f: dict[str, Any]) -> None:
	bodies = model.get("bodies", [])
	objects = {o["name"]: o for o in model.get("objects", [])}
	result = model.get("result_objects", [])
	problems: list[str] = []
	if len(bodies) != 1:
		problems.append(f"found {len(bodies)} PartDesign Body(ies), expected exactly 1")
	body = bodies[0] if len(bodies) == 1 else None
	if body and result != [body["name"]]:
		others = [r for r in result if r != body["name"]]
		if others:
			problems.append("solids outside the Body: " + ", ".join(objects.get(r, {}).get("label", r) for r in others))
	built_from: list[str] = []
	if body:
		feats = [objects[n] for n in body.get("features", []) if n in objects]
		disallowed = [o for o in feats if o["type"] not in ALLOWED_BODY_FEATURES | AUXILIARY]
		if disallowed:
			problems.append("non-parametric or primitive features: " + ", ".join(f"{o['label']} ({o['type'].split('::')[-1]})" for o in disallowed))
		additive = [o for o in feats if o["type"] in SKETCH_BASED_ADDITIVE and o.get("profile")]
		if not additive:
			problems.append("no sketch-based additive feature (Pad, Revolution, …) was found")
		for o in feats:
			if o["type"] in ALLOWED_BODY_FEATURES:
				src = f" from {objects[o['profile']]['label']}" if o.get("profile") in objects else ""
				built_from.append(f"{o['type'].split('::')[-1]}{src}")
	f["features.ok"] = not problems
	f["features.ok.detail"] = sentence(problems) if problems else f"Body '{body['label']}' is built from: {', '.join(built_from)}."  # type: ignore[index]


def _sketch_facts(model: dict[str, Any], f: dict[str, Any]) -> None:
	sketches = model.get("sketches", [])
	if not sketches:
		f["sketches.ok"] = False
		f["sketches.ok.detail"] = "No sketches were found; features must be built from constrained sketches."
		return
	problems = []
	for s in sketches:
		name = s.get("label") or s.get("name")
		issues = []
		if s.get("conflicting"):
			issues.append("conflicting constraints")
		if s.get("redundant"):
			issues.append("redundant constraints")
		if s.get("malformed"):
			issues.append("malformed constraints")
		dof = s.get("dof")
		if dof is None and s.get("fully_constrained") is not True:
			issues.append("constraint state could not be determined")
		elif dof is not None and dof > 0:
			issues.append(f"{dof} degree(s) of freedom left")
		if issues:
			problems.append(f"{name}: " + ", ".join(issues))
	f["sketches.ok"] = not problems
	f["sketches.ok.detail"] = ("; ".join(problems) + ".") if problems else f"All {len(sketches)} sketch(es) are fully constrained."


COMMON = {"solid.valid", "solid.volume_mm3", "features.ok", "sketches.ok"}


# ── CAD-01: stepped shaft ────────────────────────────────────────────────────


@register("freecad.shaft", "freecad", COMMON | {"shaft.length_mm", "shaft.diameters_mm", "shaft.section1_diameter_mm", "shaft.section2_diameter_mm"})
def shaft_facts(model: dict[str, Any]) -> dict[str, Any]:
	f, solid = _base(model)
	keys = ["shaft.length_mm", "shaft.diameters_mm", "shaft.section1_diameter_mm", "shaft.section2_diameter_mm"]
	if not solid:
		for k in keys:
			f[k] = None
		return f
	outer = [c for c in cylinder_groups(solid.get("faces", [])) if c.convex]
	if not outer:
		for k in keys:
			f[k] = None
			f[f"{k}.detail"] = "No cylindrical outer surfaces were found."
		return f
	main = max(outer, key=lambda c: c.radius)
	coaxial = [c for c in outer if main.same_axis(c)]
	if len(coaxial) != len(outer):
		f["_warnings"].append("Some cylindrical surfaces are not on the shaft axis.")
	diameters = sorted({round(c.diameter, 4) for c in coaxial}, reverse=True)
	f["shaft.diameters_mm"] = diameters
	f["shaft.length_mm"] = extent_along(_points(solid), main.axis)
	f["shaft.section1_diameter_mm"] = diameters[0]
	if len(diameters) >= 2:
		f["shaft.section2_diameter_mm"] = diameters[-1]
		if len(diameters) > 2:
			f["_warnings"].append(f"Found {len(diameters)} different diameters: {diameters}.")
	else:
		f["shaft.section2_diameter_mm"] = None
		f["shaft.section2_diameter_mm.detail"] = f"Only one diameter ({diameters[0]} mm) was found; the shaft must be stepped."
	return f


# ── CAD-02: L-bracket ────────────────────────────────────────────────────────


@register(
	"freecad.bracket",
	"freecad",
	COMMON
	| {
		"bracket.length_mm",
		"bracket.width_mm",
		"bracket.height_mm",
		"bracket.base_thickness_mm",
		"bracket.leg_thickness_mm",
		"bracket.hole_diameters_mm",
		"bracket.hole_spacing_mm",
		"bracket.hole_offsets_mm",
		"bracket.holes_centred",
		"bracket.holes_vertical",
	},
)
def bracket_facts(model: dict[str, Any]) -> dict[str, Any]:
	f, solid = _base(model)
	keys = [
		"bracket.length_mm",
		"bracket.width_mm",
		"bracket.height_mm",
		"bracket.base_thickness_mm",
		"bracket.leg_thickness_mm",
		"bracket.hole_diameters_mm",
		"bracket.hole_spacing_mm",
		"bracket.hole_offsets_mm",
		"bracket.holes_centred",
		"bracket.holes_vertical",
	]
	for k in keys:
		f[k] = None
	if not solid or not solid.get("bbox"):
		return f
	bb = solid["bbox"]
	mins, maxs = bb[:3], bb[3:]
	dims = [maxs[i] - mins[i] for i in range(3)]
	# length = longest, height = middle, width = shortest (100 × 60 × 40 by design)
	order = sorted(range(3), key=lambda i: dims[i], reverse=True)
	L, H, W = order
	axes: list[Vec] = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
	f["bracket.length_mm"], f["bracket.height_mm"], f["bracket.width_mm"] = dims[L], dims[H], dims[W]

	planes = [fc for fc in solid.get("faces", []) if fc.get("surface") == "Plane"]

	def plane_positions(axis_idx: int) -> list[float]:
		pos: list[float] = []
		for fc in planes:
			if parallel(v(fc["normal"]), axes[axis_idx]):
				p = v(fc["center"])[axis_idx]
				if all(abs(p - q) > LIN_TOL * 10 for q in pos):
					pos.append(p)
		return sorted(pos)

	def thickness(axis_idx: int) -> float | None:
		pos = plane_positions(axis_idx)
		if len(pos) < 3:
			return None
		return min(pos[1] - pos[0], pos[-1] - pos[-2])

	f["bracket.base_thickness_mm"] = thickness(H)
	f["bracket.leg_thickness_mm"] = thickness(L)
	for k in ("bracket.base_thickness_mm", "bracket.leg_thickness_mm"):
		if f[k] is None:
			f[f"{k}.detail"] = "The plate faces needed to measure this thickness were not found; is the part L-shaped?"

	holes = [c for c in cylinder_groups(solid.get("faces", [])) if not c.convex]
	f["bracket.hole_diameters_mm"] = sorted(round(c.diameter, 4) for c in holes)
	if not holes:
		f["bracket.hole_diameters_mm.detail"] = "No holes were found."
		return f
	vertical = [c for c in holes if parallel(c.axis, axes[H])]
	f["bracket.holes_vertical"] = len(vertical) == len(holes)
	f["bracket.holes_vertical.detail"] = (
		"All holes pass vertically through the base." if f["bracket.holes_vertical"] else f"{len(holes) - len(vertical)} hole(s) are not perpendicular to the base."
	)

	# The leg is at the end of the length axis where the top face (max height) sits.
	top = [fc for fc in planes if parallel(v(fc["normal"]), axes[H]) and abs(v(fc["center"])[H] - maxs[H]) < 0.01]
	if top:
		leg_at_min = v(top[0]["center"])[L] < (mins[L] + maxs[L]) / 2.0
		leg_face = mins[L] if leg_at_min else maxs[L]
		f["bracket.hole_offsets_mm"] = sorted(abs(c.center[L] - leg_face) if parallel(c.axis, axes[H]) else math.nan for c in holes)
	else:
		f["bracket.hole_offsets_mm.detail"] = "The top of the vertical leg could not be identified."

	mid_w = (mins[W] + maxs[W]) / 2.0
	off_centre = [abs(c.center[W] - mid_w) for c in holes]
	f["bracket.holes_centred"] = all(d <= 0.2 for d in off_centre)
	f["bracket.holes_centred.detail"] = (
		"Holes lie on the base centreline." if f["bracket.holes_centred"] else f"Hole centres are {', '.join(f'{d:.2f}' for d in off_centre)} mm off the base centreline."
	)
	if len(holes) == 2:
		a, b = holes
		f["bracket.hole_spacing_mm"] = dist_point_line(b.center, a.center, a.axis) if parallel(a.axis, b.axis) else None
	else:
		f["bracket.hole_spacing_mm.detail"] = f"Found {len(holes)} hole(s); spacing is defined for exactly 2."
	return f


# ── CAD-03: circular flange ──────────────────────────────────────────────────


@register(
	"freecad.flange",
	"freecad",
	COMMON
	| {
		"flange.outer_diameter_mm",
		"flange.bore_diameter_mm",
		"flange.thickness_mm",
		"flange.hole_diameters_mm",
		"flange.hole_count",
		"flange.pcd_mm",
		"flange.holes_on_pcd",
		"flange.holes_parallel",
		"flange.holes_equally_spaced",
	},
)
def flange_facts(model: dict[str, Any]) -> dict[str, Any]:
	f, solid = _base(model)
	keys = [
		"flange.outer_diameter_mm",
		"flange.bore_diameter_mm",
		"flange.thickness_mm",
		"flange.hole_diameters_mm",
		"flange.hole_count",
		"flange.pcd_mm",
		"flange.holes_on_pcd",
		"flange.holes_parallel",
		"flange.holes_equally_spaced",
	]
	for k in keys:
		f[k] = None
	if not solid:
		return f
	groups = cylinder_groups(solid.get("faces", []))
	outer = [c for c in groups if c.convex]
	if not outer:
		f["flange.outer_diameter_mm.detail"] = "No cylindrical outer surface was found."
		return f
	main = max(outer, key=lambda c: c.radius)
	f["flange.outer_diameter_mm"] = main.diameter
	f["flange.thickness_mm"] = extent_along(_points(solid), main.axis)

	concave = [c for c in groups if not c.convex]
	bores = [c for c in concave if main.same_axis(c)]
	holes = [c for c in concave if not main.same_axis(c)]
	if bores:
		f["flange.bore_diameter_mm"] = max(c.diameter for c in bores)
	else:
		f["flange.bore_diameter_mm.detail"] = "No central bore coaxial with the outer diameter was found."

	f["flange.hole_count"] = len(holes)
	f["flange.hole_diameters_mm"] = sorted(round(c.diameter, 4) for c in holes)
	if not holes:
		f["flange.hole_diameters_mm.detail"] = "No mounting holes were found."
		return f
	f["flange.holes_parallel"] = all(parallel(c.axis, main.axis) for c in holes)
	f["flange.holes_parallel.detail"] = "All mounting holes run parallel to the flange axis." if f["flange.holes_parallel"] else "Some mounting holes are not parallel to the flange axis."

	radii = [dist_point_line(c.center, main.center, main.axis) for c in holes]
	f["flange.pcd_mm"] = 2.0 * sum(radii) / len(radii)
	spread = max(radii) - min(radii)
	f["flange.holes_on_pcd"] = spread <= 0.2
	f["flange.holes_on_pcd.detail"] = f"Hole centres lie at radii {', '.join(f'{r:.3f}' for r in radii)} mm from the axis (spread {spread:.3f} mm)."

	# Angular spacing in the plane perpendicular to the main axis.
	ax = main.axis
	ref = (1.0, 0.0, 0.0) if abs(ax[0]) < 0.9 else (0.0, 1.0, 0.0)
	u = unit(cross(ax, ref))
	w = cross(ax, u)
	angles = []
	for c in holes:
		d = sub(c.center, main.center)
		d = sub(d, tuple(dot(d, ax) * a for a in ax))  # type: ignore[arg-type]
		angles.append(math.degrees(math.atan2(dot(d, w), dot(d, u))) % 360.0)
	angles.sort()
	gaps = [(angles[(i + 1) % len(angles)] - angles[i]) % 360.0 for i in range(len(angles))]
	if len(angles) == 1:
		gaps = [360.0]
	target = 360.0 / len(angles)
	equal = all(abs(g - target) <= 0.5 for g in gaps)
	f["flange.holes_equally_spaced"] = equal
	f["flange.holes_equally_spaced.detail"] = f"Angular gaps between holes: {', '.join(f'{g:.2f}°' for g in gaps)}."
	return f
