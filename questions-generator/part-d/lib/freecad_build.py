"""Build a FreeCAD PartDesign part from a spec (run with FreeCAD's Python, in the executor-freecad image).

    python freecad_build.py SPEC_JSON OUTPUT.FCStd

Specs (specs/<id>.json, "reference" or one of "traps"), all in mm:
    {"kind": "shaft", "sections": [[30, 60], [20, 40]]}                       # [diameter, length] from one end; one section = a plain rod
    {"kind": "bracket", "length": 120, "height": 80, "width": 50, "base_t": 10, "leg_t": 10,
     "hole_d": 8, "hole_offsets": [40, 100]}                                    # offsets from the leg's outer face
    {"kind": "flange", "od": 150, "bore": 60, "t": 15, "holes": 6, "hole_d": 12, "pcd": 115}
Every sketch is fully constrained. Prints the solid's volume.
"""

import json
import math
import sys

sys.path.append("/opt/conda/lib")
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402

V = App.Vector


def attach(sketch, body, role):
	sketch.AttachmentSupport = [([f for f in body.Origin.OriginFeatures if f.Role == role][0], "")]
	sketch.MapMode = "FlatFace"


def polyline(sk, pts):
	n = len(pts)
	for i in range(n):
		a, b = pts[i], pts[(i + 1) % n]
		sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
	for i in range(n):
		sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1))


def circle(sk, x, y, d):
	"""A circle fixed by its diameter and its centre's distances from the origin."""
	i = sk.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), d / 2.0), False)
	sk.addConstraint(Sketcher.Constraint("Diameter", i, d))
	if abs(x) < 1e-9 and abs(y) < 1e-9:
		sk.addConstraint(Sketcher.Constraint("Coincident", i, 3, -1, 1))
		return i
	if abs(y) < 1e-9:
		sk.addConstraint(Sketcher.Constraint("PointOnObject", i, 3, -1))
	else:
		sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, i, 3, y))
	if abs(x) < 1e-9:
		sk.addConstraint(Sketcher.Constraint("PointOnObject", i, 3, -2))
	else:
		sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, i, 3, x))
	return i


def shaft(doc, body, s):
	"""Half-profile revolved about the sketch's H axis; sections from x = 0 (one section is a plain rod)."""
	sk = body.newObject("Sketcher::SketchObject", "ShaftProfile")
	attach(sk, body, "XY_Plane")
	if len(s["sections"]) == 1:
		(d1, l1), = s["sections"]
		polyline(sk, [(0, 0), (l1, 0), (l1, d1 / 2), (0, d1 / 2)])
		sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
		sk.addConstraint(Sketcher.Constraint("Horizontal", 2))
		sk.addConstraint(Sketcher.Constraint("Vertical", 1))
		sk.addConstraint(Sketcher.Constraint("Vertical", 3))
		sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
		sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, float(l1)))
		sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, d1 / 2))
	else:
		(d1, l1), (d2, l2) = s["sections"]
		total = l1 + l2
		polyline(sk, [(0, 0), (total, 0), (total, d2 / 2), (l1, d2 / 2), (l1, d1 / 2), (0, d1 / 2)])
		for i in (0, 2, 4):
			sk.addConstraint(Sketcher.Constraint("Horizontal", i))
		for i in (1, 3, 5):
			sk.addConstraint(Sketcher.Constraint("Vertical", i))
		sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
		sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, float(total)))
		sk.addConstraint(Sketcher.Constraint("DistanceX", 4, 2, 4, 1, float(l1)))
		sk.addConstraint(Sketcher.Constraint("DistanceY", 5, 2, 5, 1, d1 / 2))
		sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, d2 / 2))
	rev = body.newObject("PartDesign::Revolution", "Revolution")
	rev.Profile = sk
	rev.ReferenceAxis = (sk, ["H_Axis"])
	rev.Angle = 360.0


def bracket(doc, body, s):
	"""L profile on the XZ plane (x = length, z = height) padded symmetrically to the width; holes down through the base."""
	L, H, W, tb, tl = (float(s[k]) for k in ("length", "height", "width", "base_t", "leg_t"))
	sk = body.newObject("Sketcher::SketchObject", "LProfile")
	attach(sk, body, "XZ_Plane")
	polyline(sk, [(0, 0), (L, 0), (L, tb), (tl, tb), (tl, H), (0, H)])
	for i in (0, 2, 4):
		sk.addConstraint(Sketcher.Constraint("Horizontal", i))
	for i in (1, 3, 5):
		sk.addConstraint(Sketcher.Constraint("Vertical", i))
	sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
	sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, L))
	sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, tb))
	sk.addConstraint(Sketcher.Constraint("DistanceY", 5, 2, 5, 1, H))
	sk.addConstraint(Sketcher.Constraint("DistanceX", 4, 2, 4, 1, tl))
	pad = body.newObject("PartDesign::Pad", "Pad")
	pad.Profile = sk
	pad.Length = W
	pad.Midplane = True
	doc.recompute()
	holes = body.newObject("Sketcher::SketchObject", "BaseHoles")
	attach(holes, body, "XY_Plane")
	for x in s["hole_offsets"]:
		circle(holes, float(x), 0.0, float(s["hole_d"]))
	pocket = body.newObject("PartDesign::Pocket", "Holes")
	pocket.Profile = holes
	pocket.Type = "ThroughAll"
	pocket.Midplane = True


def flange(doc, body, s):
	"""Two concentric circles padded to the thickness, then the bolt holes on the pitch circle pocketed through."""
	disc = body.newObject("Sketcher::SketchObject", "Disc")
	attach(disc, body, "XY_Plane")
	circle(disc, 0.0, 0.0, float(s["od"]))
	if s.get("bore"):
		circle(disc, 0.0, 0.0, float(s["bore"]))
	pad = body.newObject("PartDesign::Pad", "Pad")
	pad.Profile = disc
	pad.Length = float(s["t"])
	doc.recompute()
	holes = body.newObject("Sketcher::SketchObject", "BoltHoles")
	attach(holes, body, "XY_Plane")
	r = float(s["pcd"]) / 2.0
	for k in range(int(s["holes"])):
		a = 2 * math.pi * k / int(s["holes"]) + math.radians(float(s.get("start_deg", 0)))
		x, y = round(r * math.cos(a), 9), round(r * math.sin(a), 9)
		circle(holes, x, y, float(s["hole_d"]))
	pocket = body.newObject("PartDesign::Pocket", "Holes")
	pocket.Profile = holes
	pocket.Type = "ThroughAll"
	pocket.Midplane = True


def build(spec, out):
	doc = App.newDocument("Part")
	body = doc.addObject("PartDesign::Body", "Body")
	{"shaft": shaft, "bracket": bracket, "flange": flange}[spec["kind"]](doc, body, spec)
	doc.recompute()
	bad = [o.Label for o in doc.Objects if o.isDerivedFrom("Sketcher::SketchObject") and o.solve() != 0]
	if bad:
		raise SystemExit(f"sketches that don't solve: {bad}")
	doc.saveAs(out)
	print(json.dumps({"volume_mm3": round(body.Shape.Volume, 3), "valid": body.Shape.isValid()}), flush=True)


if __name__ == "__main__":
	build(json.loads(open(sys.argv[1]).read()), sys.argv[2])
