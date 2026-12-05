"""Write an OpenFOAM case from a spec and zip it (plain Python, runs on the host).

    python openfoam_case.py SPEC_JSON OUTPUT.zip [--folder NAME]

Specs (specs/<id>.json, "reference" or one of "traps"), SI units:
    {"kind": "cavity", "size": 0.1, "lid": 1.0, "nu": 1e-3, "cells": 40, "dt": 0.0025, "end": 1.0}
    {"kind": "channel", "length": 1.0, "height": 0.1, "nu": 1e-5, "u_mean": 0.01, "nx": 100, "ny": 20, "iters": 2000}
Optional for traps: "solver", "lid_bc" (cavity lid U type), "wall_bc" (channel wall U type), "skip" (files left out).
The case folder in the zip is named after the kind (cavity/, channel/), as the template's is.
"""

import json
import sys
import zipfile
from pathlib import Path

HEAD = "FoamFile {{ version 2.0; format ascii; class {cls}; object {obj}; }}\n"


def g(v: float) -> str:
	return f"{v:.10g}"


def cavity(s: dict) -> dict[str, str]:
	n, lid, L = int(s["cells"]), float(s["lid"]), float(s["size"])
	lid_bc = s.get("lid_bc", "fixedValue")
	lid_u = f"{{ type {lid_bc}; value uniform ({g(lid)} 0 0); }}" if lid_bc == "fixedValue" else f"{{ type {lid_bc}; }}"
	every = max(1, round(float(s["end"]) / float(s["dt"])))
	return {
		"system/blockMeshDict": HEAD.format(cls="dictionary", obj="blockMeshDict") + f"""scale {g(L)};
vertices ( (0 0 0) (1 0 0) (1 1 0) (0 1 0) (0 0 0.1) (1 0 0.1) (1 1 0.1) (0 1 0.1) );
blocks ( hex (0 1 2 3 4 5 6 7) ({n} {n} 1) simpleGrading (1 1 1) );
boundary (
  movingWall {{ type wall; faces ( (3 7 6 2) ); }}
  fixedWalls {{ type wall; faces ( (0 4 7 3) (2 6 5 1) (1 5 4 0) ); }}
  frontAndBack {{ type empty; faces ( (0 3 2 1) (4 5 6 7) ); }}
);
""",
		"system/controlDict": HEAD.format(cls="dictionary", obj="controlDict") + f"""application {s.get("solver", "icoFoam")};
startFrom startTime; startTime 0; stopAt endTime; endTime {g(float(s["end"]))}; deltaT {g(float(s["dt"]))};
writeControl timeStep; writeInterval {every}; purgeWrite 0; writeFormat ascii; writePrecision 8;
writeCompression off; timeFormat general; timePrecision 6; runTimeModifiable false;
""",
		"system/fvSchemes": HEAD.format(cls="dictionary", obj="fvSchemes") + """ddtSchemes { default Euler; }
gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) Gauss linear; }
laplacianSchemes { default Gauss linear orthogonal; }
interpolationSchemes { default linear; }
snGradSchemes { default orthogonal; }
""",
		"system/fvSolution": HEAD.format(cls="dictionary", obj="fvSolution") + """solvers {
  p { solver PCG; preconditioner DIC; tolerance 1e-06; relTol 0.05; }
  pFinal { $p; relTol 0; }
  U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-05; relTol 0; }
}
PISO { nCorrectors 2; nNonOrthogonalCorrectors 0; pRefCell 0; pRefValue 0; }
""",
		"constant/transportProperties": HEAD.format(cls="dictionary", obj="transportProperties") + f"nu {g(float(s['nu']))};\n",
		"0/U": HEAD.format(cls="volVectorField", obj="U") + f"""dimensions [0 1 -1 0 0 0 0];
internalField uniform (0 0 0);
boundaryField {{
  movingWall {lid_u}
  fixedWalls {{ type noSlip; }}
  frontAndBack {{ type empty; }}
}}
""",
		"0/p": HEAD.format(cls="volScalarField", obj="p") + """dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField {
  movingWall { type zeroGradient; }
  fixedWalls { type zeroGradient; }
  frontAndBack { type empty; }
}
""",
	}


def channel(s: dict) -> dict[str, str]:
	Lx, h, um = float(s["length"]), float(s["height"]), float(s["u_mean"])
	nx, ny, iters = int(s["nx"]), int(s["ny"]), int(s["iters"])
	wall = s.get("wall_bc", "noSlip")
	return {
		"system/blockMeshDict": HEAD.format(cls="dictionary", obj="blockMeshDict") + f"""scale 1;
vertices ( (0 0 0) ({g(Lx)} 0 0) ({g(Lx)} {g(h)} 0) (0 {g(h)} 0) (0 0 {g(h / 10)}) ({g(Lx)} 0 {g(h / 10)}) ({g(Lx)} {g(h)} {g(h / 10)}) (0 {g(h)} {g(h / 10)}) );
blocks ( hex (0 1 2 3 4 5 6 7) ({nx} {ny} 1) simpleGrading (1 1 1) );
boundary (
  inlet {{ type patch; faces ( (0 4 7 3) ); }}
  outlet {{ type patch; faces ( (1 2 6 5) ); }}
  walls {{ type wall; faces ( (0 1 5 4) (3 7 6 2) ); }}
  frontAndBack {{ type empty; faces ( (0 3 2 1) (4 5 6 7) ); }}
);
""",
		"system/controlDict": HEAD.format(cls="dictionary", obj="controlDict") + f"""application {s.get("solver", "simpleFoam")};
startFrom startTime; startTime 0; stopAt endTime; endTime {iters}; deltaT 1;
writeControl timeStep; writeInterval {iters}; purgeWrite 0; writeFormat ascii; writePrecision 8;
writeCompression off; timeFormat general; timePrecision 6; runTimeModifiable false;
""",
		"system/fvSchemes": HEAD.format(cls="dictionary", obj="fvSchemes") + """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwind grad(U); div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
""",
		"system/fvSolution": HEAD.format(cls="dictionary", obj="fvSolution") + """solvers {
  p { solver GAMG; smoother GaussSeidel; tolerance 1e-08; relTol 0.05; }
  U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-09; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent yes; residualControl { p 1e-6; U 1e-7; } }
relaxationFactors { equations { U 0.9; ".*" 0.9; } }
""",
		"constant/transportProperties": HEAD.format(cls="dictionary", obj="transportProperties") + f"transportModel Newtonian;\nnu {g(float(s['nu']))};\n",
		"constant/turbulenceProperties": HEAD.format(cls="dictionary", obj="turbulenceProperties") + "simulationType laminar;\n",
		"0/U": HEAD.format(cls="volVectorField", obj="U") + f"""dimensions [0 1 -1 0 0 0 0];
internalField uniform ({g(um)} 0 0);
boundaryField {{
  inlet {{ type fixedValue; value uniform ({g(um)} 0 0); }}
  outlet {{ type zeroGradient; }}
  walls {{ type {wall}; }}
  frontAndBack {{ type empty; }}
}}
""",
		"0/p": HEAD.format(cls="volScalarField", obj="p") + """dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField {
  inlet { type zeroGradient; }
  outlet { type fixedValue; value uniform 0; }
  walls { type zeroGradient; }
  frontAndBack { type empty; }
}
""",
	}


def write(spec: dict, out: Path, folder: str | None = None) -> None:
	files = {"cavity": cavity, "channel": channel}[spec["kind"]](spec)
	for skip in spec.get("skip", []):
		files.pop(skip)
	top = folder or spec["kind"]
	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
		for rel in sorted(files):
			info = zipfile.ZipInfo(f"{top}/{rel}", date_time=(2026, 1, 1, 0, 0, 0))  # fixed date: same spec, same bytes
			info.compress_type = zipfile.ZIP_DEFLATED
			info.external_attr = 0o644 << 16
			z.writestr(info, files[rel])


if __name__ == "__main__":
	args = sys.argv[1:]
	folder = args[args.index("--folder") + 1] if "--folder" in args else None
	write(json.loads(Path(args[0]).read_text()), Path(args[1]), folder)
