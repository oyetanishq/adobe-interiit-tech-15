#!/bin/sh
# Representative FreeCAD workload, traced at image build time to decide which
# files the slim runtime image needs: extract the template's FCStd files (reference
# and wrong variants), run its reference builder, and build + extract a model
# that uses a broad set of PartDesign/Part/Spreadsheet features.
set -e
PY=/opt/conda/bin/python
OUT=$(mktemp -d)
WORK=$(mktemp -d)
check() { $PY -c "import json,sys; m=json.load(open(sys.argv[1])); assert 'fatal' not in m and m['solid'], m.get('fatal')" "$OUT/model.json"; }
for f in /trace/templates/freecad/reference/*.FCStd /trace/templates/freecad/tests/*.FCStd; do
	rm -f "$OUT"/*
	$PY /trace/extract.py "$f" "$OUT"
	check
done
for b in /trace/templates/freecad/reference/build.py; do
	$PY "$b" "$WORK/built.FCStd" > /dev/null
done
$PY /trace/freecad_features.py "$WORK/features.FCStd"
rm -f "$OUT"/*
$PY /trace/extract.py "$WORK/features.FCStd" "$OUT"
check
# Worker-side stdlib needs (TLS for the LLM API etc.); the whole stdlib and its native deps are copied anyway.
$PY -c "import ssl, json, zipfile, xml.etree.ElementTree, struct, resource, subprocess, sqlite3, lzma, bz2, ctypes, uuid, decimal, hashlib; ssl.create_default_context()"
echo "workload ok"
