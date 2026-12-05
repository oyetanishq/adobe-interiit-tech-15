"""Build the CAD-03 reference solution (run with FreeCAD's Python).

    python build.py <output.FCStd>

Two concentric circles padded 12 mm, then four Ø10 holes on an 80 mm PCD pocketed through.
"""

import os
import sys

sys.path.append("/opt/conda/lib")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # cad_helpers.py sits next to this file
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402
from cad_helpers import attach  # noqa: E402

V = App.Vector


def build(out):
	doc = App.newDocument("Flange")
	body = doc.addObject("PartDesign::Body", "Body")

	disc = body.newObject("Sketcher::SketchObject", "Disc")
	attach(disc, body, "XY_Plane")
	for i, d in enumerate((120.0, 40.0)):
		disc.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), d / 2.0), False)
		disc.addConstraint(Sketcher.Constraint("Coincident", i, 3, -1, 1))
		disc.addConstraint(Sketcher.Constraint("Diameter", i, d))
	pad = body.newObject("PartDesign::Pad", "Pad")
	pad.Profile = disc
	pad.Length = 12.0

	holes = body.newObject("Sketcher::SketchObject", "BoltHoles")
	attach(holes, body, "XY_Plane")
	centres = [(40.0, 0.0), (-40.0, 0.0), (0.0, 40.0), (0.0, -40.0)]
	for i, (x, y) in enumerate(centres):
		holes.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), 5.0), False)
		holes.addConstraint(Sketcher.Constraint("Diameter", i, 10.0))
	holes.addConstraint(Sketcher.Constraint("PointOnObject", 0, 3, -1))
	holes.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 3, 40.0))
	holes.addConstraint(Sketcher.Constraint("PointOnObject", 1, 3, -1))
	holes.addConstraint(Sketcher.Constraint("DistanceX", 1, 3, -1, 1, 40.0))
	holes.addConstraint(Sketcher.Constraint("PointOnObject", 2, 3, -2))
	holes.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 2, 3, 40.0))
	holes.addConstraint(Sketcher.Constraint("PointOnObject", 3, 3, -2))
	holes.addConstraint(Sketcher.Constraint("DistanceY", 3, 3, -1, 1, 40.0))

	pocket = body.newObject("PartDesign::Pocket", "Holes")
	pocket.Profile = holes
	pocket.Type = "ThroughAll"
	pocket.Midplane = True
	doc.recompute()
	doc.saveAs(out)
	return doc


if __name__ == "__main__":
	build(sys.argv[1])
