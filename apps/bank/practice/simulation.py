"""Export parameterized exercises using the existing PRAXIS simulation rubrics."""

from __future__ import annotations

import io
import math
import re
import tokenize
import zipfile
from pathlib import Path

import yaml

FAMILIES = {
    "dwsim-01": ("process_balances.material", "Mix two water feeds", "dwsim"),
    "dwsim-02": ("process_balances.energy", "Size the duty for a water heater", "dwsim"),
    "dwsim-03": ("process_thermo.equilibrium", "Flash an ethanol–water feed", "dwsim"),
    "cad-01": ("cad_modeling.stepped_shafts", "Model a stepped shaft", "freecad"),
    "cad-02": ("cad_modeling.mounting_brackets", "Model a mounting bracket", "freecad"),
    "cad-03": ("cad_modeling.circular_flanges", "Model a circular flange", "freecad"),
    "cfd-01": ("cfd_modeling.channel_flow", "Validate laminar channel flow", "openfoam"),
    "cfd-02": ("cfd_modeling.cavity_flow", "Validate lid-driven cavity flow", "openfoam"),
}
SCALES = tuple(n / 20 for n in range(10, 31) if n != 20)


def numeric_literals(source: str, numbers, scale: float) -> str:
    """Scale geometry literals in the pinned reference builder without editing indices."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return tokenize.untokenize([
        token._replace(string=repr(round(float(token.string) * scale, 10)))
        if token.type == tokenize.NUMBER and token.string in numbers else token
        for token in tokens
    ])


def criteria(spec):
    for criterion in spec["rubric"]:
        yield criterion
        yield from criterion.get("items", ())


def scale_values(value, factor):
    if isinstance(value, list):
        return [scale_values(item, factor) for item in value]
    return round(value * factor, 10)


def simulation_setup(family, spec, build, scale):
    rows = []
    if family.startswith("cad-"):
        lengths = {
            "cad-01": ("100", "40", "10", "15", "100.0", "40.0", "10.0", "15.0"),
            "cad-02": ("100", "60", "10", "100.0", "60.0", "40.0", "10.0", "25.0", "85.0", "5.0"),
            "cad-03": ("120.0", "40.0", "12.0", "10.0", "5.0"),
        }
        build = numeric_literals(build, lengths[family], scale)
        for criterion in criteria(spec):
            unit = criterion.get("unit")
            if unit == "mm":
                criterion["expected"] = scale_values(criterion["expected"], scale)
                criterion.pop("description", None)
            elif unit == "mm³":
                criterion["expected"] = scale_values(criterion["expected"], scale ** 3)
                criterion["description"] = "The total volume verifies both section lengths."
        for row in spec["given"]["rows"]:
            label, value = row
            rows.append([label, re.sub(r"(\d+) mm", lambda m: f"{int(m[1]) * scale:g} mm", str(value))])
        volumes = {"cad-01": 15000 * math.pi, "cad-02": 60000 - 500 * math.pi, "cad-03": 37200 * math.pi}
        spec["expected_outputs"]["rows"] = [["Analytical volume", f"{volumes[family] * scale ** 3:.4f} mm³"]]
        spec["constraints"] = [
            c.replace("follow the drawing for orientation", "use the specified orientation")
            for c in spec["constraints"]
        ]
        return rows, build

    if family == "dwsim-01":
        build = numeric_literals(build, ("100.0", "200.0"), scale)
        # The feed table has three columns, so preserve the original order.
        rows = spec["given"]["rows"]
        rows[1] = ["Mass flow", f"{100 * scale:g} kg/h", f"{200 * scale:g} kg/h"]
        spec["expected_outputs"]["rows"][0][1] = f"{300 * scale:g} kg/h"
        flow = {"mixer.outlet.mass_flow_kg_h"}
        feed_flow = "mass_flow_kg_h"
    elif family == "dwsim-02":
        build = numeric_literals(build, ("500.0",), scale)
        rows = spec["given"]["rows"]
        rows[1][1] = f"{500 * scale:g} kg/h"
        flow = {"heater.duty_kw"}
        feed_flow = "mass_flow_kg_h"
    else:
        build = numeric_literals(build, ("40.0", "60.0"), scale)
        rows = spec["given"]["rows"]
        rows[2][1] = f"{100 * scale:g} kmol/h"
        flow = set()
        feed_flow = "molar_flow_kmol_h"
    if family in ("dwsim-01", "dwsim-02"):
        spec["constraints"].insert(0, "Use the Steam Tables property package for water.")
    for criterion in criteria(spec):
        if criterion.get("fact") == "feeds":
            for stream in criterion["expected"]:
                stream[feed_flow][0] = scale_values(stream[feed_flow][0], scale)
        if criterion.get("fact") in flow:
            criterion["expected"] = scale_values(criterion["expected"], scale)
        if criterion["id"] == "feed":
            criterion["description"] = "The feed matches the given conditions and composition."
    return rows, build


def foam_setup(family, spec, case: Path, target: Path, scale: float):
    channel = family == "cfd-01"
    grading = spec["grading"]
    if channel:
        speed, viscosity, patch = 0.01 * scale, 1e-5 * scale, "inlet"
        grading["u_mean"] = speed
        grading["nu"] = viscosity
        spec["given"]["rows"][2][1] = f"{speed:g} m/s, uniform"
        spec["given"]["rows"][3][1] = f"{viscosity:g} m²/s"
        spec["expected_outputs"]["rows"][0][1] = f"Poiseuille profile with u_max = {1.5 * speed:g} m/s"
        spec["expected_outputs"]["rows"][1][1] = f"{-12 * viscosity * speed / grading['height'] ** 2:g} m/s² (kinematic)"
    else:
        speed, viscosity, patch = scale, 0.001 * scale, "movingWall"
        grading["lid_speed"] = speed
        spec["given"]["rows"][1][1] = f"{speed:g} m/s in +x, top wall"
        spec["given"]["rows"][2][1] = f"{viscosity:g} m²/s"
        spec["constraints"][1] = f"Run to at least {1 / scale:.8g} s and write the final time."
    grading["patches"][patch]["U"]["value"][0] = speed
    next(c for c in criteria(spec) if c["id"] == "nu")["expected"] = viscosity
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(case.rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(case).as_posix()
            value = path.read_text()
            if name == "0/U":
                value = re.sub(r"value uniform \([^)]*\)", f"value uniform ({speed:.12g} 0 0)", value)
            elif name == "constant/transportProperties":
                value = re.sub(r"\bnu [^;]+;", f"nu {viscosity:.12g};", value)
            elif not channel and name == "system/controlDict":
                value = value.replace("endTime 1.0;", f"endTime {1 / scale:.12g};")
                value = value.replace("deltaT 0.0025;", f"deltaT {0.0025 / scale:.12g};")
            archive.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), value,
                             compress_type=zipfile.ZIP_DEFLATED)


def export(family: str, number: int, dest: Path, source: Path):
    topic, title, software = FAMILIES[family]
    scale = SCALES[number - 1]
    cid = f"{family}-practice-{number:02d}"
    root = dest / cid
    (root / "reference").mkdir(parents=True)
    template = source / family
    spec = yaml.safe_load((template / "challenge.yaml").read_text())
    title = f"{title} · Design case {number:02d}"
    spec.update(id=cid, title=title, summary=title, featured=False)
    reference = template / "reference"
    if software == "openfoam":
        foam_setup(family, spec, reference / "case", root / "reference" / "solution.zip", scale)
    else:
        rows, code = simulation_setup(family, spec, (reference / "build.py").read_text(), scale)
        spec["given"]["rows"] = rows
        if family == "cad-02":
            (root / "reference" / "cad_helpers.py").write_text(
                (source / "cad-01" / "reference" / "build.py").read_text()
            )
            code = code.replace("from build import attach, polyline", "from cad_helpers import attach, polyline")
        elif family == "cad-03":
            (root / "reference" / "cad_helpers.py").write_text(
                (source / "cad-01" / "reference" / "build.py").read_text()
            )
            code = code.replace("from build import attach", "from cad_helpers import attach")
        (root / "reference" / "build.py").write_text(code)
    (root / "challenge.yaml").write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
    context = {
        "dwsim-01": "A utility skid combines two water feeds before distributing the blend. Close the adiabatic mass and energy balances and obtain the outlet temperature.",
        "dwsim-02": "A water wash line must reach its temperature setpoint. Size the steady heating duty at the specified throughput and connect the product and heat streams.",
        "dwsim-03": "A solvent recovery pilot sends a binary feed to a flash drum. Resolve both phase flows and determine the ethanol mole fraction of each product.",
        "cad-01": "A rotating assembly needs two concentric cylindrical seats. Put the larger seat at one end, make a square shoulder between the sections, and constrain the generating profile.",
        "cad-02": "A right-angle support mounts to a flat base with two bolts. Build the horizontal plate and the perpendicular leg as one body, with both bolt holes through the horizontal plate.",
        "cad-03": "A round interface plate locates on a central bore. Keep the bore concentric with the plate and start the four equally spaced through-holes at zero degrees.",
        "cfd-01": "A straight slit conveys an incompressible liquid. Recover the downstream velocity parabola, estimate the pressure gradient and verify conservation across the inlet and outlet.",
        "cfd-02": "A translating belt drives circulation in a sealed square pocket. Match the dimensionless vertical and horizontal centreline velocities at Reynolds number 100.",
    }[family]
    given = spec["given"]
    table = [given["columns"], ["---"] * len(given["columns"]), *given["rows"]]
    markdown = "\n".join("| " + " | ".join(row) + " |" for row in table)
    constraints = "\n".join(f"- {c}" for c in spec["constraints"])
    (root / "statement.md").write_text(f"# {title}\n\n{context}\n\n{markdown}\n\n{constraints}\n")
    return cid, topic
