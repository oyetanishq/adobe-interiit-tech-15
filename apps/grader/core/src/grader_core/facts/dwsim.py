"""Facts for DWSIM flowsheets.

Input: the normalized model written by ``apps/worker/extractors/dwsim/extract.py``
(SI units). Output units: °C, kPa, kg/h, kmol/h, kW, mole fractions.

The heater and flash targets come from the challenge's ``grading:`` block (heater: ``feed_temperature_c``,
``outlet_temperature_c``; flash: ``feed_temperature_c``, ``feed_pressure_kpa``, ``key_component``). Without
them, the values of the original template tasks apply (25 → 80 °C; 84 °C, 1 atm, ethanol).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from grader_core.challenges import LoadedChallenge
from grader_core.facts import register, sentence

ATM_KPA = 101.325

# DWSIM class name → canonical unit-operation type
UNIT_OP_TYPES = {
	"Mixer": "mixer",
	"Splitter": "splitter",
	"Heater": "heater",
	"Cooler": "cooler",
	"Vessel": "separator",
	"Pump": "pump",
	"Valve": "valve",
	"Compressor": "compressor",
	"Expander": "expander",
	"HeatExchanger": "heat_exchanger",
	"Pipe": "pipe",
	"Tank": "tank",
	"ComponentSeparator": "component_separator",
}

PROPERTY_PACKAGES = [
	("nrtl", ("nrtl",)),
	("uniquac", ("uniquac",)),
	("modified-unifac", ("modified unifac", "modifiedunifac", "unifac (dortmund)", "unifac-dortmund")),
	("unifac", ("unifac",)),
	("wilson", ("wilson",)),
	("raoult", ("raoult", "ideal")),
	("steam-tables", ("steam tables", "steamtables", "iapws")),
	("peng-robinson", ("peng-robinson", "pengrobinson", "(pr)")),
	("srk", ("soave", "srk")),
	("coolprop", ("coolprop",)),
	("chao-seader", ("chao-seader", "chaoseader")),
	("grayson-streed", ("grayson", "streed")),
	("lee-kesler-plocker", ("lee-kesler", "leekesler")),
	("pc-saft", ("pc-saft", "pcsaft")),
]


def canonical_property_package(name: str, cls: str = "") -> str:
	text = f"{name} {cls}".lower()
	for canon, needles in PROPERTY_PACKAGES:
		if any(n in text for n in needles):
			return canon
	return name.strip().lower() or cls.strip().lower()


@dataclass
class Flowsheet:
	model: dict[str, Any]
	objects: dict[str, dict[str, Any]] = field(default_factory=dict)
	streams: dict[str, dict[str, Any]] = field(default_factory=dict)
	energy: dict[str, dict[str, Any]] = field(default_factory=dict)
	unit_ops: dict[str, dict[str, Any]] = field(default_factory=dict)
	upstream: dict[str, str] = field(default_factory=dict)  # stream id → unit op id feeding it
	downstream: dict[str, str] = field(default_factory=dict)  # stream id → unit op id it feeds

	@classmethod
	def build(cls, model: dict[str, Any]) -> "Flowsheet":
		fs = cls(model=model)
		for o in model.get("objects", []):
			fs.objects[o["id"]] = o
			kind = o.get("kind")
			if kind == "material_stream":
				fs.streams[o["id"]] = o
			elif kind == "energy_stream":
				fs.energy[o["id"]] = o
			else:
				fs.unit_ops[o["id"]] = o
		for uid, u in fs.unit_ops.items():
			for sid in u.get("inlets", []):
				if sid:
					fs.downstream[sid] = uid
			for sid in u.get("outlets", []):
				if sid:
					fs.upstream[sid] = uid
		return fs

	def uo_type(self, u: dict[str, Any]) -> str:
		return UNIT_OP_TYPES.get(u.get("class", ""), (u.get("class") or "unknown").lower())

	def of_type(self, t: str) -> list[dict[str, Any]]:
		return [u for u in self.unit_ops.values() if self.uo_type(u) == t]

	def feeds(self) -> list[dict[str, Any]]:
		return [s for sid, s in self.streams.items() if sid not in self.upstream and sid in self.downstream]

	def products(self) -> list[dict[str, Any]]:
		return [s for sid, s in self.streams.items() if sid in self.upstream and sid not in self.downstream]

	def dangling(self) -> list[dict[str, Any]]:
		return [s for sid, s in self.streams.items() if sid not in self.upstream and sid not in self.downstream]

	def material_ports(self, ids: list[str | None]) -> list[str]:
		return [i for i in ids if i and i in self.streams]

	def energy_ports(self, ids: list[str | None]) -> list[str]:
		return [i for i in ids if i and i in self.energy]

	def tag(self, oid: str | None) -> str:
		return self.objects.get(oid or "", {}).get("tag", "?")


def stream_view(s: dict[str, Any]) -> dict[str, Any]:
	"""Material stream → display/check units."""
	p = s.get("props", {})
	view: dict[str, Any] = {"tag": s.get("tag")}
	if p.get("temperature_k") is not None:
		view["temperature_c"] = p["temperature_k"] - 273.15
	if p.get("pressure_pa") is not None:
		view["pressure_kpa"] = p["pressure_pa"] / 1000.0
	if p.get("mass_flow_kg_s") is not None:
		view["mass_flow_kg_h"] = p["mass_flow_kg_s"] * 3600.0
	if p.get("molar_flow_mol_s") is not None:
		view["molar_flow_kmol_h"] = p["molar_flow_mol_s"] * 3.6
	if p.get("vapor_fraction") is not None:
		view["vapor_fraction"] = p["vapor_fraction"]
	for comp, x in (p.get("mole_fractions") or {}).items():
		view[f"x_{comp.lower()}"] = x
	return view


def _base(model: dict[str, Any]) -> tuple[Flowsheet, dict[str, Any]]:
	fs = Flowsheet.build(model)
	f: dict[str, Any] = {"_warnings": list(model.get("warnings", []))}

	f["compounds"] = list(model.get("compounds", []))
	pps = model.get("property_packages", [])
	if pps:
		pp = pps[0]
		f["property_package"] = canonical_property_package(pp.get("name", ""), pp.get("class", ""))
		f["property_package.label"] = pp.get("name") or pp.get("class")
		if len(pps) > 1:
			f["_warnings"].append(f"{len(pps)} property packages found; the first ({pp.get('name')}) was used for grading.")
	else:
		f["property_package"] = None
		f["property_package.detail"] = "No property package is defined in the flowsheet."

	errors = list(model.get("solver_errors", []))
	uncalculated = [o.get("tag") for o in fs.objects.values() if o.get("kind") != "energy_stream" and o.get("calculated") is False]
	converged = bool(model.get("converged")) and not errors and not uncalculated and bool(fs.unit_ops)
	f["converged"] = converged
	if converged:
		f["converged.detail"] = "The flowsheet was re-solved by the grader and converged without errors."
	else:
		parts = []
		if not fs.unit_ops:
			parts.append("no unit operations were found")
		if errors:
			parts.append("solver errors: " + "; ".join(errors[:5]))
		if uncalculated:
			parts.append("objects not calculated: " + ", ".join(map(str, uncalculated[:8])))
		f["converged.detail"] = "The flowsheet did not converge when re-solved: " + ("; ".join(parts) or "unknown reason") + "."

	feeds = fs.feeds()
	products = fs.products()
	f["feeds"] = [stream_view(s) for s in feeds]
	f["products"] = [stream_view(s) for s in products]

	feed_mass = sum((s.get("props", {}).get("mass_flow_kg_s") or 0.0) for s in feeds)
	prod_mass = sum((s.get("props", {}).get("mass_flow_kg_s") or 0.0) for s in products)
	if converged and feed_mass > 0 and products:
		err = abs(feed_mass - prod_mass) / feed_mass * 100.0
		f["mass_balance.error_pct"] = err
		f["mass_balance.error_pct.detail"] = f"Feeds {feed_mass * 3600:.4f} kg/h, products {prod_mass * 3600:.4f} kg/h."
	else:
		f["mass_balance.error_pct"] = None
		f["mass_balance.error_pct.detail"] = "A mass balance needs a converged flowsheet with connected feed and product streams."

	others = [fs.uo_type(u) for u in fs.unit_ops.values()]
	f["unit_ops"] = others
	dangling = fs.dangling()
	f["_dangling"] = [s.get("tag") for s in dangling]
	return fs, f


def _single(fs: Flowsheet, kind: str, label: str) -> tuple[dict[str, Any] | None, list[str]]:
	"""Exactly one unit op of ``kind`` and nothing else."""
	problems = []
	matches = fs.of_type(kind)
	if len(matches) != 1:
		problems.append(f"found {len(matches)} {label} unit operation(s), expected exactly 1")
	others = sorted({fs.uo_type(u) for u in fs.unit_ops.values() if fs.uo_type(u) != kind})
	if others:
		problems.append("unexpected unit operation(s): " + ", ".join(others))
	return (matches[0] if len(matches) == 1 else None), problems


def _connectivity(fs: Flowsheet, u: dict[str, Any] | None, label: str, inlets: int, outlets: list[int], f: dict[str, Any], key: str) -> None:
	"""Material inlets must be feed streams; listed outlet ports must lead to product streams."""
	problems: list[str] = []
	if u is None:
		f[key] = False
		f[f"{key}.detail"] = f"No single {label} to check."
		return
	ins = fs.material_ports(u.get("inlets", []))
	feed_ids = {s["id"] for s in fs.feeds()}
	if len(ins) != inlets:
		problems.append(f"{label} has {len(ins)} connected material inlet(s), expected {inlets}")
	not_feeds = [fs.tag(i) for i in ins if i not in feed_ids]
	if not_feeds:
		problems.append("inlet streams not fed from outside: " + ", ".join(not_feeds))
	outs = u.get("outlets", [])
	product_ids = {s["id"] for s in fs.products()}
	for port in outlets:
		sid = outs[port] if port < len(outs) else None
		if not sid or sid not in fs.streams:
			problems.append(f"{label} outlet port {port + 1} is not connected to a material stream")
		elif sid not in product_ids:
			problems.append(f"outlet stream {fs.tag(sid)} is not a product stream")
	extra = len(fs.material_ports(outs)) - len(outlets)
	if extra > 0:
		problems.append(f"{label} has {extra} unexpected extra outlet(s)")
	if f.get("_dangling"):
		problems.append("unconnected streams: " + ", ".join(map(str, f["_dangling"])))
	f[key] = not problems
	if problems:
		f[f"{key}.detail"] = sentence(problems)
	else:
		ins_tags = ", ".join(fs.tag(i) for i in ins)
		out_tags = ", ".join(fs.tag(outs[p]) for p in outlets)
		f[f"{key}.detail"] = f"{u.get('tag')} takes {ins_tags} and produces {out_tags}."


def _outlet(fs: Flowsheet, u: dict[str, Any] | None, port: int = 0) -> dict[str, Any] | None:
	if u is None:
		return None
	outs = u.get("outlets", [])
	sid = outs[port] if port < len(outs) else None
	s = fs.streams.get(sid or "")
	return stream_view(s) if s else None


COMMON = {"compounds", "property_package", "converged", "feeds", "products", "mass_balance.error_pct", "unit_ops"}


# ── DWSIM-01: Mixer ──────────────────────────────────────────────────────────


@register(
	"dwsim.mixer",
	"dwsim",
	COMMON | {"mixer.configured", "mixer.connected", "mixer.outlet.mass_flow_kg_h", "mixer.outlet.temperature_c"},
)
def mixer_facts(model: dict[str, Any]) -> dict[str, Any]:
	fs, f = _base(model)
	mixer, problems = _single(fs, "mixer", "Mixer")
	f["mixer.configured"] = not problems
	f["mixer.configured.detail"] = sentence(problems) if problems else f"One Mixer ({mixer.get('tag')}) and no other unit operations."  # type: ignore[union-attr]
	_connectivity(fs, mixer, "Mixer", 2, [0], f, "mixer.connected")
	out = _outlet(fs, mixer) if f["converged"] else None
	f["mixer.outlet.mass_flow_kg_h"] = out.get("mass_flow_kg_h") if out else None
	f["mixer.outlet.temperature_c"] = out.get("temperature_c") if out else None
	if out is None:
		f["mixer.outlet.mass_flow_kg_h.detail"] = f["mixer.outlet.temperature_c.detail"] = "No converged Mixer outlet stream was found."
	return f


# ── DWSIM-02: Heater ─────────────────────────────────────────────────────────


@register(
	"dwsim.heater",
	"dwsim",
	COMMON | {"heater.configured", "heater.connected", "heater.outlet.temperature_c", "heater.duty_kw"},
)
def heater_facts(model: dict[str, Any], challenge: LoadedChallenge | None = None) -> dict[str, Any]:
	g = challenge.definition.grading if challenge else {}
	target_c = float(g.get("outlet_temperature_c", 80.0))
	rise_k = target_c - float(g.get("feed_temperature_c", 25.0))
	fs, f = _base(model)
	heater, problems = _single(fs, "heater", "Heater")
	target_k = target_c + 273.15
	if heater is not None:
		p = heater.get("props", {})
		mode = str(p.get("calc_mode", ""))
		if "OutletTemperature" in mode:
			t = p.get("outlet_temperature_k")
			if t is None or abs(t - target_k) > 0.2:
				problems.append(f"outlet temperature spec is {(t or 0) - 273.15:.2f} °C, expected {target_c:g} °C")
		elif "TemperatureChange" in mode:
			dt = p.get("temperature_change_k")
			if dt is None or abs(dt - rise_k) > 0.2:
				problems.append(f"temperature change spec is {dt} K, expected {rise_k:g} K")
		else:
			problems.append(f"calculation mode is '{mode or 'unknown'}'; specify the outlet temperature ({target_c:g} °C)")
	f["heater.configured"] = not problems
	f["heater.configured.detail"] = sentence(problems) if problems else f"Heater {heater.get('tag')} specifies an outlet temperature of {target_c:g} °C."  # type: ignore[union-attr]
	_connectivity(fs, heater, "Heater", 1, [0], f, "heater.connected")
	if heater is not None and f["heater.connected"] and not fs.energy_ports(heater.get("inlets", []) + heater.get("outlets", [])):
		f["_warnings"].append("The Heater has no energy stream connected; DWSIM computed the duty internally.")

	out = _outlet(fs, heater) if f["converged"] else None
	f["heater.outlet.temperature_c"] = out.get("temperature_c") if out else None
	duty = None
	if heater is not None and f["converged"]:
		duty = heater.get("props", {}).get("heat_added_kw")
		if duty is None:
			es = fs.energy_ports(heater.get("inlets", []) + heater.get("outlets", []))
			if es:
				duty = fs.energy[es[0]].get("props", {}).get("power_kw")
	f["heater.duty_kw"] = duty
	if out is None:
		f["heater.outlet.temperature_c.detail"] = "No converged Heater outlet stream was found."
	if duty is None:
		f["heater.duty_kw.detail"] = "The heat duty could not be read from a converged Heater."
	return f


# ── DWSIM-03: Flash separation ───────────────────────────────────────────────


@register(
	"dwsim.flash",
	"dwsim",
	COMMON
	| {
		"separator.configured",
		"separator.connected",
		"flash.vapor_fraction",
		"flash.vapor.x_ethanol",
		"flash.liquid.x_ethanol",
		"flash.ref.vapor_fraction",
		"flash.ref.vapor.x_ethanol",
		"flash.ref.liquid.x_ethanol",
		"component_balance.ethanol_error_pct",
		"flash.vapor.x_key",
		"flash.liquid.x_key",
		"flash.ref.vapor.x_key",
		"flash.ref.liquid.x_key",
		"component_balance.key_error_pct",
	},
)
def flash_facts(model: dict[str, Any], challenge: LoadedChallenge | None = None) -> dict[str, Any]:
	"""``*.x_key`` and ``component_balance.key_error_pct`` follow ``grading.key_component``; the ``*_ethanol``
	names always mean ethanol (the template task's rubric uses them)."""
	g = challenge.definition.grading if challenge else {}
	feed_t_c = float(g.get("feed_temperature_c", 84.0))
	feed_p_kpa = float(g.get("feed_pressure_kpa", ATM_KPA))
	key = str(g.get("key_component", "Ethanol"))
	fs, f = _base(model)
	sep, problems = _single(fs, "separator", "gas-liquid separator")
	feed_t_k, feed_p_pa = feed_t_c + 273.15, feed_p_kpa * 1000.0
	if sep is not None:
		p = sep.get("props", {})
		if p.get("override_pressure"):
			fp = p.get("flash_pressure_pa")
			if fp is None or abs(fp - feed_p_pa) > 500.0:
				problems.append(f"separator pressure is overridden to {(fp or 0) / 1000:.3f} kPa, expected {feed_p_kpa:g} kPa")
		if p.get("override_temperature"):
			ft = p.get("flash_temperature_k")
			if ft is None or abs(ft - feed_t_k) > 0.2:
				problems.append(f"separator temperature is overridden to {(ft or 0) - 273.15:.2f} °C, expected {feed_t_c:g} °C (isothermal)")
	f["separator.configured"] = not problems
	f["separator.configured.detail"] = (
		sentence(problems) if problems else f"One separator ({sep.get('tag')}) operating at the feed pressure ({feed_p_kpa:g} kPa), isothermal at {feed_t_c:g} °C."  # type: ignore[union-attr]
	)
	_connectivity(fs, sep, "Separator", 1, [0, 1], f, "separator.connected")

	feed = fs.feeds()[0] if len(fs.feeds()) == 1 else None
	vap = _outlet(fs, sep, 0) if f["converged"] else None
	liq = _outlet(fs, sep, 1) if f["converged"] else None
	feed_v = stream_view(feed) if feed else None

	vf = None
	if vap and feed_v and feed_v.get("molar_flow_kmol_h"):
		vf = (vap.get("molar_flow_kmol_h") or 0.0) / feed_v["molar_flow_kmol_h"]
	f["flash.vapor_fraction"] = vf
	if f["flash.vapor_fraction"] is None:
		f["flash.vapor_fraction.detail"] = "Vapour and liquid outlet streams of a converged separator are required."
	for label, name in (("ethanol", "Ethanol"), ("key", key)):
		_flash_component(f, model, sep, feed_v, vap, liq, label, name)
	return f


def _flash_component(
	f: dict[str, Any], model: dict[str, Any], sep: dict[str, Any] | None, feed_v: dict[str, Any] | None,
	vap: dict[str, Any] | None, liq: dict[str, Any] | None, label: str, name: str,
) -> None:
	"""Phase compositions, the independent re-flash and the component balance for one compound.
	Facts are ``flash.<phase>.x_<label>``, ``flash.ref.<phase>.x_<label>`` and ``component_balance.<label>_error_pct``."""
	xk = f"x_{name.lower()}"
	for phase, s in (("vapor", vap), ("liquid", liq)):
		k = f"flash.{phase}.x_{label}"
		if s is None:
			f[k] = None
			f[f"{k}.detail"] = "Vapour and liquid outlet streams of a converged separator are required."
		elif (s.get("molar_flow_kmol_h") or 0.0) <= 1e-9:
			f[k] = None  # phase absent: composition is not meaningful
			f[f"{k}.detail"] = f"Your {'vapour' if phase == 'vapor' else 'liquid'} product has no flow."
		else:
			f[k] = s.get(xk)

	ref = (model.get("separator_flashes") or {}).get(sep["id"]) if sep else None
	keys = ("flash.ref.vapor_fraction", f"flash.ref.vapor.x_{label}", f"flash.ref.liquid.x_{label}")
	if ref and not ref.get("error"):
		rvf = ref.get("vapor_fraction")
		f[keys[0]] = rvf
		f[keys[1]] = (ref.get("vapor_mole_fractions") or {}).get(name)
		f[keys[2]] = (ref.get("liquid_mole_fractions") or {}).get(name)
		where = "an independent flash of your feed at the separator conditions (with your property package)"
		if rvf is not None and rvf <= 1e-9:
			f[keys[1]] = None
			f[f"{keys[1]}.detail"] = f"{where} predicts no vapour phase."
		if rvf is not None and rvf >= 1 - 1e-9:
			f[keys[2]] = None
			f[f"{keys[2]}.detail"] = f"{where} predicts no liquid phase."
	else:
		reason = (ref or {}).get("error") or "no separator feed could be re-flashed"
		for k in keys:
			f[k] = None
			f[f"{k}.detail"] = reason

	err_key = f"component_balance.{label}_error_pct"
	err = None
	if f["converged"] and feed_v and vap and liq:
		n_in = (feed_v.get("molar_flow_kmol_h") or 0.0) * (feed_v.get(xk) or 0.0)
		n_out = (vap.get("molar_flow_kmol_h") or 0.0) * (vap.get(xk) or 0.0) + (liq.get("molar_flow_kmol_h") or 0.0) * (liq.get(xk) or 0.0)
		if n_in > 0:
			err = abs(n_in - n_out) / n_in * 100.0
			f[f"{err_key}.detail"] = f"{name} in {n_in:.4f} kmol/h, out {n_out:.4f} kmol/h."
	f[err_key] = err
	if err is None:
		f.setdefault(f"{err_key}.detail", f"A {name.lower()} balance needs a converged separator with feed, vapour and liquid streams.")
