#!/bin/sh
# Representative OpenFOAM workload, traced at image build time to decide which files the
# slim runtime needs: the template's reference and wrong variants through the real executor,
# plus the cavity re-run with pimpleFoam so all allowed solvers are exercised.
# (slip_walls never converges and only repeats simpleFoam, so it is skipped to keep builds fast.)
set -e
export ENGINE_PARAMS='{"solvers": ["icoFoam", "simpleFoam", "pimpleFoam"], "max_cells": 50000}'
WORK=$(mktemp -d)
python3 - "$WORK/pimple.zip" <<'PY'
import re, sys, zipfile
src = zipfile.ZipFile("/trace/templates/openfoam/reference/solution.zip")
out = zipfile.ZipFile(sys.argv[1], "w")
for n in src.namelist():
    data = src.read(n).decode()
    if n.endswith("system/controlDict"):
        data = data.replace("application icoFoam;", "application pimpleFoam;").replace("endTime 1.0;", "endTime 0.05;")
    if n.endswith("system/fvSolution"):
        data = data.replace("PISO {", "PIMPLE { nOuterCorrectors 1; ").replace("U { solver", "\"(U|UFinal)\" { solver")
    if n.endswith("system/fvSchemes"):
        data = data.replace("div(phi,U) Gauss linear;", "div(phi,U) Gauss linear; div((nuEff*dev2(T(grad(U))))) Gauss linear;")
    out.writestr(n, data)
top = src.namelist()[0].split("/")[0]
out.writestr(f"{top}/constant/turbulenceProperties", "FoamFile { version 2.0; format ascii; class dictionary; object turbulenceProperties; }\nsimulationType laminar;\n")
out.close()
PY
for f in /trace/templates/openfoam/reference/solution.zip $(ls /trace/templates/openfoam/tests/*.zip | grep -v -e attack -e slip_walls) "$WORK/pimple.zip"; do
	rm -rf "$WORK/out"
	python3 /app/executor/executor.py run "$f" "$WORK/out"
	python3 -c "import json,sys; m=json.load(open(sys.argv[1])); assert 'fatal' not in m and m['mesh']['cells'], (sys.argv[1], m.get('fatal'))" "$WORK/out/model.json"
	echo "traced: $f"
done
echo "workload ok"
