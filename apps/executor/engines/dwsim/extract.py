"""DWSIM extractor: load an untrusted flowsheet headlessly, re-solve it, write a normalized model.

    python extract.py <input.dwxmz|.dwxml> <output_dir>

Runs in a sandboxed subprocess started by the worker, with pythonnet hosting the
.NET runtime and the DWSIM engine from ``$DWSIM_BIN``. It must not import project
code. Writes ``<output_dir>/model.json`` (see grader_core.facts.dwsim); on a fatal
problem it contains ``{"fatal": {"code", "message"}}``.

Results saved in the file are never trusted: the flowsheet is always re-solved.
"""

import json
import math
import os
import sys
import xml.etree.ElementTree as ET
import zipfile

MAX_XML_BYTES = 200 * 1024 * 1024
MAX_OBJECTS = 500

UO = "DWSIM.UnitOperations.UnitOperations."
ALLOWED_CLASSES = {
	"DWSIM.Thermodynamics.Streams.MaterialStream",
	"DWSIM.UnitOperations.Streams.EnergyStream",
	*(UO + n for n in ("Mixer", "Splitter", "Heater", "Cooler", "Vessel", "Pump", "Valve", "Compressor", "Expander", "HeatExchanger", "Pipe", "Tank", "ComponentSeparator")),
}


def write(outdir, payload):
	with open(os.path.join(outdir, "model.json"), "w") as fh:
		json.dump(payload, fh, allow_nan=False)


def fatal(outdir, code, message):
	write(outdir, {"application": "dwsim", "fatal": {"code": code, "message": message}})
	sys.exit(0)


def read_xml(path, outdir):
	try:
		if zipfile.is_zipfile(path):
			with zipfile.ZipFile(path) as z:
				entries = [i for i in z.infolist() if i.filename.lower().endswith(".xml")]
				if len(entries) != 1 or entries[0].file_size > MAX_XML_BYTES:
					fatal(outdir, "corrupt_file", "The .dwxmz archive must contain exactly one simulation XML file.")
				data = z.read(entries[0])
		else:
			with open(path, "rb") as fh:
				data = fh.read(MAX_XML_BYTES + 1)
		return ET.fromstring(data)
	except SystemExit:
		raise
	except Exception:
		fatal(outdir, "corrupt_file", "The file is not a readable DWSIM simulation.")


def precheck(path, outdir):
	"""Refuse scripts, CAPE-OPEN objects and unsupported blocks before DWSIM loads anything."""
	root = read_xml(path, outdir)
	if root.tag != "DWSIM_Simulation_Data":
		fatal(outdir, "corrupt_file", "The file is not a DWSIM simulation.")
	objs = root.find("SimulationObjects")
	types = [(o.findtext("Type") or "").strip() for o in (objs if objs is not None else [])]
	if len(types) > MAX_OBJECTS:
		fatal(outdir, "rejected", f"The flowsheet has too many objects ({len(types)}).")
	bad = sorted({t.split(".")[-1] or "unknown" for t in types if t not in ALLOWED_CLASSES})
	if bad:
		fatal(outdir, "rejected", "Unsupported or unsafe flowsheet objects: " + ", ".join(bad) + ". Use standard streams and unit operations only.")
	pps = root.find("PropertyPackages")
	for p in pps if pps is not None else []:
		if "CAPEOPEN" in (p.findtext("Type") or "").upper():
			fatal(outdir, "rejected", "CAPE-OPEN property packages are not supported.")
	scripts = root.find("ScriptItems")
	if scripts is not None and len(scripts):
		fatal(outdir, "rejected", "Flowsheets containing scripts are not accepted.")
	info = root.find("GeneralInfo")
	return (info.findtext("BuildVersion") if info is not None else None) or None


def num(x):
	if x is None:
		return None
	try:
		f = float(x)
	except (TypeError, ValueError):
		return None
	return None if math.isnan(f) or math.isinf(f) else f


def fractions(phase):
	try:
		return {str(k): num(phase.Compounds[k].MoleFraction) for k in phase.Compounds.Keys}
	except Exception:
		return {}


def stream_props(ms):
	vf = num(ms.Phases[2].Properties.molarfraction)
	p = {
		"temperature_k": num(ms.GetTemperature()),
		"pressure_pa": num(ms.GetPressure()),
		"mass_flow_kg_s": num(ms.GetMassFlow()),
		"molar_flow_mol_s": num(ms.GetMolarFlow()),
		"vapor_fraction": vf,
		"mole_fractions": fractions(ms.Phases[0]),
	}
	if vf is not None and vf > 1e-9:
		p["vapor_mole_fractions"] = fractions(ms.Phases[2])
	if vf is None or vf < 1 - 1e-9:
		p["liquid_mole_fractions"] = fractions(ms.Phases[1])
	return p


def unit_op_props(o, cls):
	if cls in ("Heater", "Cooler"):
		return {
			"calc_mode": str(o.CalcMode),
			"outlet_temperature_k": num(o.OutletTemperature),
			"temperature_change_k": num(o.DeltaT),
			"heat_added_kw": num(o.DeltaQ),
			"pressure_drop_pa": num(o.DeltaP),
			"outlet_vapor_fraction": num(o.OutletVaporFraction),
		}
	if cls == "Vessel":
		return {
			"override_temperature": bool(o.OverrideT),
			"flash_temperature_k": num(o.FlashTemperature),
			"override_pressure": bool(o.OverrideP),
			"flash_pressure_pa": num(o.FlashPressure),
		}
	if cls == "Mixer":
		return {"pressure_behavior": str(getattr(o, "PressureCalculation", ""))}
	return {}


def reflash(feed, vessel):
	"""Independent PT flash of the separator feed with the flowsheet's own property package."""
	t = num(vessel.FlashTemperature) if vessel.OverrideT else num(feed.GetTemperature())
	p = num(vessel.FlashPressure) if vessel.OverrideP else num(feed.GetPressure())
	c = feed.Clone()
	c.PropertyPackage = feed.PropertyPackage
	c.SetTemperature(t)
	c.SetPressure(p)
	c.Calculate(True, True)
	vf = num(c.Phases[2].Properties.molarfraction) or 0.0
	return {
		"temperature_k": t,
		"pressure_pa": p,
		"vapor_fraction": vf,
		"vapor_mole_fractions": fractions(c.Phases[2]) if vf > 1e-9 else {},
		"liquid_mole_fractions": fractions(c.Phases[1]) if vf < 1 - 1e-9 else {},
	}


def main(path, outdir):
	file_version = precheck(path, outdir)

	from pythonnet import load

	load("coreclr")
	import clr

	sys.path.append(os.environ.get("DWSIM_BIN", "/opt/dwsim"))
	for asm in ("DWSIM.Automation.FluentAPI", "DWSIM.Automation", "DWSIM.Interfaces", "DWSIM.Thermodynamics", "DWSIM.UnitOperations", "DWSIM.SharedClasses"):
		clr.AddReference(asm)
	from DWSIM.Automation.FluentAPI import Flowsheet

	try:
		fs = Flowsheet.Load(path)
	except Exception:
		fatal(outdir, "corrupt_file", "DWSIM could not load the flowsheet.")
	inner = fs.Inner

	live = {kv.Key: kv.Value.__implementation__ for kv in inner.SimulationObjects}
	bad = sorted({o.GetType().FullName.split(".")[-1] for o in live.values() if o.GetType().FullName not in ALLOWED_CLASSES})
	if bad:
		fatal(outdir, "rejected", "Unsupported or unsafe flowsheet objects: " + ", ".join(bad) + ".")

	solver_errors = []
	try:
		for e in fs.TrySolve():
			solver_errors.append(str(getattr(e, "Message", e))[:300])
	except Exception as e:
		solver_errors.append(str(getattr(e, "Message", e))[:300])

	objects = []
	vessels = []
	for oid, o in live.items():
		go = o.GraphicObject
		cls = o.GetType().Name
		full = o.GetType().FullName
		kind = "material_stream" if full.endswith("MaterialStream") else "energy_stream" if full.endswith("EnergyStream") else "unit_op"
		entry = {
			"id": str(oid),
			"tag": str(go.Tag),
			"kind": kind,
			"class": cls,
			"x": num(go.X),
			"y": num(go.Y),
			"calculated": bool(o.Calculated),
			"error": str(o.ErrorMessage or "")[:300] or None,
		}
		if kind == "unit_op":
			entry["inlets"] = [str(c.AttachedConnector.AttachedFrom.Name) if c.IsAttached else None for c in go.InputConnectors]
			entry["outlets"] = [str(c.AttachedConnector.AttachedTo.Name) if c.IsAttached else None for c in go.OutputConnectors]
			ec = go.EnergyConnector
			if ec is not None and ec.IsAttached:
				entry["outlets"].append(str(ec.AttachedConnector.AttachedTo.Name))
			entry["props"] = unit_op_props(o, cls)
			if cls == "Vessel":
				vessels.append((entry, o))
		elif kind == "material_stream":
			entry["props"] = stream_props(o)
		else:
			entry["props"] = {"power_kw": num(o.EnergyFlow)}
		objects.append(entry)

	separator_flashes = {}
	for entry, vessel in vessels:
		feed_id = next((i for i in entry["inlets"] if i and i in live and live[i].GetType().Name == "MaterialStream"), None)
		if feed_id is None:
			separator_flashes[entry["id"]] = {"error": "The separator has no connected feed stream."}
			continue
		try:
			separator_flashes[entry["id"]] = reflash(live[feed_id], vessel)
		except Exception as e:
			separator_flashes[entry["id"]] = {"error": f"Reference flash failed: {str(getattr(e, 'Message', e))[:200]}"}

	pps = []
	for kv in inner.PropertyPackages:
		pp = kv.Value.__implementation__
		pps.append({"name": str(pp.ComponentName), "class": pp.GetType().Name})

	converged = not solver_errors and all(o["calculated"] for o in objects if o["kind"] != "energy_stream")
	write(
		outdir,
		{
			"application": "dwsim",
			"app_version": os.environ.get("DWSIM_VERSION"),
			"file_version": file_version,
			"converged": converged,
			"solver_errors": solver_errors,
			"compounds": [str(k) for k in inner.SelectedCompounds.Keys],
			"property_packages": pps,
			"objects": objects,
			"separator_flashes": separator_flashes,
			"warnings": [],
		},
	)


if __name__ == "__main__":
	if len(sys.argv) not in (3, 4):  # <input> <out_dir> [params.json]
		print("usage: extract.py <input.dwxmz|.dwxml> <output_dir>", file=sys.stderr)
		sys.exit(2)
	main(sys.argv[1], sys.argv[2])
	sys.stdout.flush()
	os._exit(0)  # DWSIM keeps background threads alive; exit hard once model.json is written
