"""Exercise a broad set of FreeCAD features so the build-time trace captures
every library a student's model might need (run with FreeCAD's Python).

    python freecad_features.py <output.FCStd>
"""

import os
import sys

sys.path.append("/opt/conda/lib")
import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402

V = App.Vector
out = sys.argv[1]
doc = App.newDocument("Features")


def plane(body, role):
	return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def rect_sketch(body, name, w, h, role="XY_Plane"):
	sk = body.newObject("Sketcher::SketchObject", name)
	sk.AttachmentSupport = [(plane(body, role), "")]
	sk.MapMode = "FlatFace"
	pts = [V(0, 0, 0), V(w, 0, 0), V(w, h, 0), V(0, h, 0)]
	for i in range(4):
		sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
	for i in range(4):
		sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
	return sk


body = doc.addObject("PartDesign::Body", "Body")
pad = body.newObject("PartDesign::Pad", "Pad")
pad.Profile = rect_sketch(body, "Base", 60, 40)
pad.Length = 10
doc.recompute()

holes = body.newObject("Sketcher::SketchObject", "HoleSketch")
holes.AttachmentSupport = [(pad, "Face6")]
holes.MapMode = "FlatFace"
holes.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
doc.recompute()
hole = body.newObject("PartDesign::Hole", "Hole")
hole.Profile = holes
doc.recompute()
hole.Diameter = 6
hole.Depth = 5
hole.Threaded = True
hole.ThreadType = "ISOMetricProfile"
hole.ThreadSize = "M6"
doc.recompute()

pocket_sk = body.newObject("Sketcher::SketchObject", "PocketSketch")
pocket_sk.AttachmentSupport = [(pad, "Face6")]
pocket_sk.MapMode = "FlatFace"
pocket_sk.addGeometry(Part.Circle(V(40, 20, 0), V(0, 0, 1), 4), False)
pocket = body.newObject("PartDesign::Pocket", "Pocket")
pocket.Profile = pocket_sk
pocket.Length = 4
doc.recompute()

polar = body.newObject("PartDesign::PolarPattern", "Polar")
polar.Originals = [pocket]
polar.Axis = (pocket_sk, ["N_Axis"])
polar.Occurrences = 3
linear = body.newObject("PartDesign::LinearPattern", "Linear")
linear.Originals = [hole]
linear.Direction = (pad.Profile[0], ["H_Axis"])  # Profile is (sketch, subelements)
linear.Length = 30
linear.Occurrences = 2
mirror = body.newObject("PartDesign::Mirrored", "Mirror")
mirror.Originals = [hole]
mirror.MirrorPlane = (pad.Profile[0], ["V_Axis"])
doc.recompute()

fillet = body.newObject("PartDesign::Fillet", "Fillet")
fillet.Base = (mirror, ["Edge1"])
fillet.Radius = 1
chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
chamfer.Base = (fillet, ["Edge3"])
chamfer.Size = 0.5
doc.recompute()

rev_sk = rect_sketch(body, "RevProfile", 5, 8, role="XZ_Plane")
rev_sk.Placement.Base = V(70, 0, 0)
rev = body.newObject("PartDesign::Revolution", "Revolution")
rev.Profile = rev_sk
rev.ReferenceAxis = (rev_sk, ["V_Axis"])
rev.Angle = 180
groove_sk = rect_sketch(body, "GrooveProfile", 2, 2, role="XZ_Plane")
groove = body.newObject("PartDesign::Groove", "Groove")
groove.Profile = groove_sk
groove.ReferenceAxis = (groove_sk, ["V_Axis"])
groove.Angle = 90

# Part workbench primitives and booleans
box = doc.addObject("Part::Box", "Box")
cyl = doc.addObject("Part::Cylinder", "Cyl")
cyl.Radius = 3
cyl.Height = 20
cut = doc.addObject("Part::Cut", "Cut")
cut.Base, cut.Tool = box, cyl
fuse = doc.addObject("Part::MultiFuse", "Fuse")
fuse.Shapes = [doc.addObject("Part::Sphere", "Sphere"), doc.addObject("Part::Cone", "Cone"), doc.addObject("Part::Torus", "Torus")]
common = doc.addObject("Part::MultiCommon", "Common")
common.Shapes = [doc.addObject("Part::Box", "B2"), doc.addObject("Part::Wedge", "Wedge")]
ext = doc.addObject("Part::Extrusion", "Extrude")
ext.Base = doc.addObject("Part::Circle", "Circle")
ext.LengthFwd = 5
ext.Solid = True
pfillet = doc.addObject("Part::Fillet", "PartFillet")
pfillet.Base = cut
pfillet.Edges = [(1, 1.0, 1.0)]

sheet = doc.addObject("Spreadsheet::Sheet", "Params")
sheet.set("A1", "=2 * 21 mm")
sheet.setAlias("A1", "thickness")
pad.setExpression("Length", "Params.thickness / 4")

doc.recompute()
shape = body.Shape
shape.exportStep(os.path.join(os.path.dirname(out), "features.step"))
shape.exportBrep(os.path.join(os.path.dirname(out), "features.brep"))
Part.read(os.path.join(os.path.dirname(out), "features.step"))
doc.saveAs(out)
App.closeDocument(doc.Name)
print("features ok")
