"""FreeCAD extractor: open an untrusted .FCStd headlessly and write a normalized model.

    python extract.py <input.FCStd> <output_dir>

Runs inside FreeCAD's own Python (conda env), in a sandboxed subprocess started
by the worker. It must not import project code. Writes:

- ``<output_dir>/model.json``  normalized model (see grader_core.facts.freecad)
- ``<output_dir>/preview.stl`` tessellated preview of the graded solid (if any)

On a fatal problem ``model.json`` contains ``{"fatal": {"code", "message"}}``.
"""

import json
import os
import sys
import xml.etree.ElementTree as ET
import zipfile

FREECAD_LIB = os.environ.get("FREECAD_LIB", "/opt/conda/lib")
if FREECAD_LIB not in sys.path:
	sys.path.append(FREECAD_LIB)

MAX_VERTICES = 5000
MAX_FACES = 2000
MAX_OBJECTS = 2000
MAX_TRIANGLES = 400_000

DATUM_TYPES = {
	"Sketcher::SketchObject",
	"App::Origin",
	"App::Line",
	"App::Plane",
	"App::Point",
	"App::LocalCoordinateSystem",
	"PartDesign::Plane",
	"PartDesign::Line",
	"PartDesign::Point",
	"PartDesign::CoordinateSystem",
	"PartDesign::ShapeBinder",
	"PartDesign::SubShapeBinder",
	"Spreadsheet::Sheet",
}
CONTAINERS = {"PartDesign::Body", "App::Part", "App::DocumentObjectGroup"}


def write(outdir, payload):
	with open(os.path.join(outdir, "model.json"), "w") as fh:
		json.dump(payload, fh)


def fatal(outdir, code, message):
	write(outdir, {"application": "freecad", "fatal": {"code": code, "message": message}})
	sys.exit(0)


def precheck(path, outdir):
	"""Refuse scripted objects before FreeCAD restores any Python proxies."""
	try:
		with zipfile.ZipFile(path) as z:
			root = ET.fromstring(z.read("Document.xml"))
	except Exception:
		fatal(outdir, "corrupt_file", "The file is not a readable FreeCAD document.")
	types = [o.get("type", "") for o in root.iter("Object") if o.get("type")]
	if len(types) > MAX_OBJECTS:
		fatal(outdir, "rejected", f"The document has too many objects ({len(types)}).")
	scripted = sorted({t for t in types if "Python" in t})
	if scripted:
		fatal(outdir, "rejected", "Scripted (Python) objects are not allowed: " + ", ".join(scripted))


def vec(p):
	return [float(p.x), float(p.y), float(p.z)]


def describe_faces(shape):
	faces = []
	for f in shape.Faces[:MAX_FACES]:
		surf = f.Surface
		kind = type(surf).__name__
		entry = {"surface": kind, "area": float(f.Area)}
		try:
			if kind == "Cylinder":
				u0, u1, v0, v1 = f.ParameterRange
				um, vm = (u0 + u1) / 2.0, (v0 + v1) / 2.0
				p = f.valueAt(um, vm)
				n = f.normalAt(um, vm)  # respects face orientation (points out of the material)
				axis = surf.Axis
				centre = surf.Center
				d = p - centre
				radial = d - axis * d.dot(axis)
				base = centre.dot(axis)
				entry.update(
					radius=float(surf.Radius),
					axis=vec(axis),
					center=vec(centre),
					convex=bool(n.dot(radial) > 0),
					span=[float(base + v0), float(base + v1)],
				)
			elif kind == "Plane":
				entry.update(normal=vec(surf.Axis), center=vec(f.CenterOfMass))
		except Exception as e:  # keep going; one odd face must not sink the run
			entry["error"] = str(e)[:200]
		faces.append(entry)
	return faces


def write_stl(shape, path):
	"""Binary STL from the geometry kernel's own tessellation (no Mesh/MeshPart/VTK needed)."""
	import struct

	points, triangles = shape.tessellate(0.1)
	if len(triangles) > MAX_TRIANGLES:  # very detailed models: coarser preview
		points, triangles = shape.tessellate(1.0)
	with open(path, "wb") as fh:
		fh.write(b"grader preview".ljust(80, b" "))
		fh.write(struct.pack("<I", len(triangles)))
		for i, j, k in triangles:
			a, b, c = points[i], points[j], points[k]
			n = (b - a).cross(c - a)
			length = n.Length
			nx, ny, nz = (n.x / length, n.y / length, n.z / length) if length > 0 else (0.0, 0.0, 0.0)
			fh.write(struct.pack("<12fH", nx, ny, nz, a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z, 0))


def result_objects(doc):
	"""Top-level solids: shape objects not consumed by another feature."""
	out = []
	for o in doc.Objects:
		if o.TypeId in DATUM_TYPES or o.TypeId == "App::Part" or o.TypeId == "App::DocumentObjectGroup":
			continue
		if o.TypeId.startswith("PartDesign::") and o.TypeId != "PartDesign::Body":
			continue  # features live inside a Body; the Body carries the result
		shape = getattr(o, "Shape", None)
		if shape is None or shape.isNull() or not shape.Solids:
			continue
		consumers = [p for p in o.InList if p.TypeId not in CONTAINERS]
		if consumers:
			continue
		out.append(o)
	return out


def main(path, outdir):
	precheck(path, outdir)
	import FreeCAD as App

	warnings = []
	try:
		doc = App.openDocument(path, True)
	except Exception:
		fatal(outdir, "corrupt_file", "FreeCAD could not open the document.")

	try:
		doc.recompute()
	except Exception as e:
		warnings.append(f"Recompute raised an error: {str(e)[:200]}")
	broken = [o.Label for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
	if broken:
		warnings.append("Objects with recompute errors: " + ", ".join(broken[:10]))

	objects = []
	for o in doc.Objects:
		parent = o.getParentGeoFeatureGroup()
		entry = {"name": o.Name, "type": o.TypeId, "label": o.Label, "body": parent.Name if parent is not None and parent.TypeId == "PartDesign::Body" else None}
		prof = getattr(o, "Profile", None)
		if prof:
			first = prof[0] if isinstance(prof, (tuple, list)) else prof
			entry["profile"] = getattr(first, "Name", None)
		objects.append(entry)

	bodies = []
	for b in doc.Objects:
		if b.TypeId == "PartDesign::Body":
			bodies.append({"name": b.Name, "label": b.Label, "tip": b.Tip.Name if b.Tip else None, "features": [f.Name for f in b.Group]})

	sketches = []
	for s in doc.Objects:
		if s.TypeId != "Sketcher::SketchObject":
			continue
		entry = {"name": s.Name, "label": s.Label, "constraint_count": int(s.ConstraintCount), "geometry_count": int(s.GeometryCount)}
		try:
			entry["solver_ok"] = s.solve() == 0
			entry["dof"] = int(s.DoF)
			entry["fully_constrained"] = bool(s.FullyConstrained)
			entry["conflicting"] = list(s.ConflictingConstraints)
			entry["redundant"] = list(s.RedundantConstraints) + list(s.PartiallyRedundantConstraints)
			entry["malformed"] = list(s.MalformedConstraints)
		except Exception as e:
			entry["error"] = str(e)[:200]
		sketches.append(entry)

	results = result_objects(doc)
	solid = None
	preview = None
	if results:
		import Part

		shape = results[0].Shape if len(results) == 1 else Part.makeCompound([o.Shape for o in results])
		solids = shape.Solids
		solid = {
			"count": len(solids),
			"valid": bool(shape.isValid()),
			"closed": all(s.isClosed() for s in solids),
			"volume": float(shape.Volume),
			"area": float(shape.Area),
			"bbox": [shape.BoundBox.XMin, shape.BoundBox.YMin, shape.BoundBox.ZMin, shape.BoundBox.XMax, shape.BoundBox.YMax, shape.BoundBox.ZMax],
			"vertices": [vec(v.Point) for v in shape.Vertexes[:MAX_VERTICES]],
			"faces": describe_faces(shape),
		}
		try:
			write_stl(shape, os.path.join(outdir, "preview.stl"))
			preview = "preview.stl"
		except Exception as e:
			warnings.append(f"Preview export failed: {str(e)[:200]}")

	write(
		outdir,
		{
			"application": "freecad",
			"app_version": ".".join(App.Version()[:3]),
			"objects": objects,
			"bodies": bodies,
			"sketches": sketches,
			"result_objects": [o.Name for o in results],
			"solid": solid,
			"preview": preview,
			"warnings": warnings,
		},
	)


if __name__ == "__main__":
	if len(sys.argv) not in (3, 4):  # <input> <out_dir> [params.json]
		print("usage: extract.py <input.FCStd> <output_dir>", file=sys.stderr)
		sys.exit(2)
	main(sys.argv[1], sys.argv[2])
