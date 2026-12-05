"""Build the CAD-01 reference solution (run with FreeCAD's Python).

    python build.py <output.FCStd>

One fully constrained half-profile sketch revolved 360° about the sketch H axis.
"""

import sys

sys.path.append("/opt/conda/lib")
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402

V = App.Vector


def origin_feature(body, role):
	return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def attach(sketch, body, role):
	sketch.AttachmentSupport = [(origin_feature(body, role), "")]
	sketch.MapMode = "FlatFace"


def polyline(sk, pts):
	n = len(pts)
	for i in range(n):
		a, b = pts[i], pts[(i + 1) % n]
		sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
	for i in range(n):
		sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1))


def build(out):
	doc = App.newDocument("Shaft")
	body = doc.addObject("PartDesign::Body", "Body")
	sk = body.newObject("Sketcher::SketchObject", "ShaftProfile")
	attach(sk, body, "XY_Plane")
	# (0,0) → (100,0) → (100,10) → (40,10) → (40,15) → (0,15)
	polyline(sk, [(0, 0), (100, 0), (100, 10), (40, 10), (40, 15), (0, 15)])
	for i in (0, 2, 4):
		sk.addConstraint(Sketcher.Constraint("Horizontal", i))
	for i in (1, 3, 5):
		sk.addConstraint(Sketcher.Constraint("Vertical", i))
	sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
	sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 100.0))  # overall length
	sk.addConstraint(Sketcher.Constraint("DistanceX", 4, 2, 4, 1, 40.0))  # section 1 length
	sk.addConstraint(Sketcher.Constraint("DistanceY", 5, 2, 5, 1, 15.0))  # section 1 radius
	sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 10.0))  # section 2 radius
	rev = body.newObject("PartDesign::Revolution", "Revolution")
	rev.Profile = sk
	rev.ReferenceAxis = (sk, ["H_Axis"])
	rev.Angle = 360.0
	doc.recompute()
	doc.saveAs(out)
	return doc


if __name__ == "__main__":
	build(sys.argv[1])
