"""Build a DWSIM flowsheet from a spec with the DWSIM Fluent API (run in the executor-dwsim image).

    python dwsim_build.py SPEC_JSON OUTPUT.dwxmz

The spec (specs/<id>.json, "reference" or one of "traps"):
    {"compounds": ["Water"], "package": "SteamTables",
     "feeds": [{"tag": "Cold", "t_c": 25, "p_kpa": 101.325, "kg_h": {"Water": 1000}}   # or "kmol_h": {...}
     "unit": {"kind": "mixer" | "heater" | "separator", "tag": "MIX-100", "outlet_c": 90}}
A heater gets an energy stream. Prints what the solved flowsheet gives, to put in the statement and editorial.
"""

import json
import os
import sys

from pythonnet import load

load("coreclr")
import clr  # noqa: E402

sys.path.append(os.environ.get("DWSIM_BIN", "/opt/dwsim"))
clr.AddReference("DWSIM.Automation.FluentAPI")
from DWSIM.Automation.FluentAPI import Flowsheet, PropertyPackages, Q  # noqa: E402
from System import Array, String  # noqa: E402


def build(spec: dict, out: str) -> None:
	package = getattr(PropertyPackages, spec["package"])
	fs = Flowsheet.Create(spec.get("name", "Flowsheet")).WithCompounds(Array[String](spec["compounds"])).WithPropertyPackage(package)
	feeds = []
	for f in spec["feeds"]:
		s = fs.AddMaterialStream(f["tag"]).At(Q.Celsius(float(f["t_c"])), Q.KiloPascal(float(f["p_kpa"])))
		for comp, kg_h in (f.get("kg_h") or {}).items():
			s.SetCompoundMassFlow(comp, kg_h / 3600.0)  # kg/s
		for comp, kmol_h in (f.get("kmol_h") or {}).items():
			s.SetCompoundMolarFlow(comp, kmol_h / 3.6)  # mol/s
		feeds.append(s)
	u = spec["unit"]
	products = []
	if u["kind"] == "mixer":
		unit = fs.AddMixer(u.get("tag", "MIX-100"))
		for i, s in enumerate(feeds):
			unit.ConnectFeed(s, i)
		products.append(fs.AddMaterialStream("Product"))
		unit.ConnectProduct(products[0], 0)
	elif u["kind"] == "heater":
		unit = fs.AddHeater(u.get("tag", "E-100")).WithOutletTemperature(Q.Celsius(float(u["outlet_c"])))
		unit.ConnectFeed(feeds[0], 0)
		products.append(fs.AddMaterialStream("Hot product"))
		unit.ConnectProduct(products[0], 0)
		unit.ConnectEnergyFeed(fs.AddEnergyStream("Q-100"), 1)
	elif u["kind"] == "separator":
		unit = fs.AddSeparator(u.get("tag", "V-100"))
		unit.ConnectFeed(feeds[0], 0)
		products += [fs.AddMaterialStream("Vapour"), fs.AddMaterialStream("Liquid")]
		unit.ConnectProduct(products[0], 0).ConnectProduct(products[1], 1)
	else:
		raise SystemExit(f"unknown unit {u['kind']}")
	fs.AutoLayout()
	errors = list(fs.TrySolve())
	if errors:
		raise SystemExit(f"did not solve: {[str(e) for e in errors]}")
	fs.Save(out, True)
	report = {"products": {}}
	for p in products:
		report["products"][p.Object.GraphicObject.Tag] = {
			"t_c": round(p.TemperatureK - 273.15, 4), "kg_h": round(p.MassFlowKgPerSecond * 3600, 4),
			"kmol_h": round(p.MolarFlowMolPerSecond * 3.6, 4),
			"x": {c: round(p.OverallMoleFraction(c), 5) for c in spec["compounds"]},
		}
	if u["kind"] == "heater":
		report["duty_kw"] = round(unit.HeatDutyKW, 3)
	if u["kind"] == "separator":
		report["vapour_fraction"] = round(products[0].MolarFlowMolPerSecond / sum(f.MolarFlowMolPerSecond for f in feeds), 5)
	print(json.dumps(report), flush=True)


if __name__ == "__main__":
	build(json.loads(open(sys.argv[1]).read()), sys.argv[2])
	os._exit(0)  # pythonnet's shutdown can hang
