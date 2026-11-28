"""Upload validation: cheap, safe structural checks before anything is queued.

Runs in the API (synchronously) and again in the worker before extraction. It
never executes or fully loads the project; it only inspects archive structure
and XML (parsed with defusedxml) to reject malformed or unsafe files early.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path, PurePosixPath

import defusedxml.ElementTree as DET

from grader_core.challenges import Challenge

MAX_ZIP_ENTRIES = 2000
MAX_UNCOMPRESSED = 300 * 1024 * 1024
MAX_XML_BYTES = 100 * 1024 * 1024
MAX_RATIO = 200  # compression ratio guard for large entries

# FreeCAD: only core workbenches; no scripted objects, no links to other files.
FREECAD_PREFIXES = ("App::", "Part::", "PartDesign::", "Sketcher::", "Spreadsheet::")
FREECAD_DENY = ("Python", "App::Link")

# DWSIM: plain streams and standard unit operations only (keep in sync with the extractor).
_UO = "DWSIM.UnitOperations.UnitOperations."
DWSIM_ALLOWED = {
	"DWSIM.Thermodynamics.Streams.MaterialStream",
	"DWSIM.UnitOperations.Streams.EnergyStream",
	*(_UO + n for n in ("Mixer", "Splitter", "Heater", "Cooler", "Vessel", "Pump", "Valve", "Compressor", "Expander", "HeatExchanger", "Pipe", "Tank", "ComponentSeparator")),
}


class UploadRejected(Exception):
	def __init__(self, code: str, message: str, http_status: int = 400):
		super().__init__(message)
		self.code = code
		self.message = message
		self.http_status = http_status


def extension_of(filename: str) -> str:
	return PurePosixPath(filename.replace("\\", "/")).suffix.lower()


def validate_upload(path: Path, ext: str, challenge: Challenge) -> None:
	"""Raise :class:`UploadRejected` if the file at ``path`` is not acceptable."""
	ext = ext.lower()
	formats = challenge.submission.formats
	if ext not in formats:
		raise UploadRejected("unsupported_format", f"Unsupported file type '{ext or 'none'}'. This challenge accepts: {', '.join(formats)}.")
	size = path.stat().st_size
	if size == 0:
		raise UploadRejected("invalid_file", "The uploaded file is empty.")
	if size > challenge.submission.max_size_mb * 1024 * 1024:
		raise UploadRejected("file_too_large", f"The file exceeds the {challenge.submission.max_size_mb} MB limit.", 413)

	if ext == ".fcstd":
		_check_fcstd(path)
	elif ext == ".dwxmz":
		_check_dwsim_root(_zip_single_xml(path))
	elif ext == ".dwxml":
		_check_dwsim_root(_parse_xml_file(path))
	elif ext in (".cpp", ".cc", ".cxx", ".py", ".sql"):
		_check_source(path)
	elif ext == ".ipynb":
		_check_notebook(path)
	elif ext == ".zip" and challenge.software == "openfoam":
		_check_openfoam_case(path)
	else:  # pragma: no cover - formats are limited by the challenge schema
		raise UploadRejected("unsupported_format", f"Unsupported file type '{ext}'.")


# ── archives & XML ───────────────────────────────────────────────────────────


def _open_zip(path: Path, what: str) -> zipfile.ZipFile:
	if not zipfile.is_zipfile(path):
		raise UploadRejected("invalid_file", f"The file is not a valid {what} (expected a ZIP container).")
	try:
		z = zipfile.ZipFile(path)
	except zipfile.BadZipFile as e:
		raise UploadRejected("invalid_file", f"The {what} archive is corrupted.") from e
	infos = z.infolist()
	if len(infos) > MAX_ZIP_ENTRIES:
		raise UploadRejected("invalid_file", f"The archive has too many entries ({len(infos)}).")
	total = 0
	for i in infos:
		name = i.filename.replace("\\", "/")
		if name.startswith("/") or ".." in PurePosixPath(name).parts or (len(name) > 1 and name[1] == ":"):
			raise UploadRejected("invalid_file", "The archive contains unsafe paths.")
		total += i.file_size
		if i.file_size > 1024 * 1024 and i.file_size > MAX_RATIO * max(i.compress_size, 1):
			raise UploadRejected("invalid_file", "The archive is suspiciously compressed.")
	if total > MAX_UNCOMPRESSED:
		raise UploadRejected("invalid_file", "The archive expands to more than the allowed size.")
	return z


def _parse_xml_bytes(data: bytes, what: str):
	try:
		return DET.fromstring(data, forbid_dtd=True)
	except Exception as e:
		raise UploadRejected("invalid_file", f"The {what} is not well-formed XML.") from e


def _parse_xml_file(path: Path):
	if path.stat().st_size > MAX_XML_BYTES:
		raise UploadRejected("file_too_large", "The simulation XML is too large.", 413)
	return _parse_xml_bytes(path.read_bytes(), "DWSIM simulation file")


def _zip_single_xml(path: Path):
	with _open_zip(path, "DWSIM .dwxmz file") as z:
		xmls = [i for i in z.infolist() if i.filename.lower().endswith(".xml")]
		if len(xmls) != 1:
			raise UploadRejected("invalid_file", "A .dwxmz file must contain exactly one simulation XML file.")
		if xmls[0].file_size > MAX_XML_BYTES:
			raise UploadRejected("file_too_large", "The simulation XML is too large.", 413)
		return _parse_xml_bytes(z.read(xmls[0]), "DWSIM simulation file")


# ── application-specific structure ───────────────────────────────────────────


def _check_source(path: Path) -> None:
	data = path.read_bytes()
	if b"\0" in data:
		raise UploadRejected("invalid_file", "The file is not a text source file.")
	try:
		text = data.decode("utf-8")
	except UnicodeDecodeError as e:
		raise UploadRejected("invalid_file", "The source file must be UTF-8 text.") from e
	if not text.strip():
		raise UploadRejected("invalid_file", "The source file is empty.")


def _check_notebook(path: Path) -> None:
	"""A Jupyter notebook: JSON with a list of cells, each with a type and text source."""
	_check_source(path)
	try:
		nb = json.loads(path.read_text(encoding="utf-8"))
	except json.JSONDecodeError as e:
		raise UploadRejected("invalid_file", "The notebook is not valid .ipynb JSON.") from e
	cells = nb.get("cells") if isinstance(nb, dict) else None
	if not isinstance(cells, list) or not cells:
		raise UploadRejected("invalid_file", "The notebook has no cells.")
	if len(cells) > 200:
		raise UploadRejected("invalid_file", "The notebook has more than 200 cells.")
	for cell in cells:
		if not isinstance(cell, dict) or cell.get("cell_type") not in ("code", "markdown", "raw"):
			raise UploadRejected("invalid_file", "The notebook has a cell of an unknown type.")
		src = cell.get("source", "")
		if not (isinstance(src, str) or (isinstance(src, list) and all(isinstance(x, str) for x in src))):
			raise UploadRejected("invalid_file", "A notebook cell's source must be text.")
	if not any(c.get("cell_type") == "code" and "".join(c.get("source") or "").strip() for c in cells):
		raise UploadRejected("invalid_file", "The notebook has no code to run.")


def _check_fcstd(path: Path) -> None:
	with _open_zip(path, "FreeCAD document") as z:
		try:
			info = z.getinfo("Document.xml")
		except KeyError as e:
			raise UploadRejected("invalid_file", "The file is not a FreeCAD document (Document.xml is missing).") from e
		if info.file_size > MAX_XML_BYTES:
			raise UploadRejected("file_too_large", "The FreeCAD document is too large.", 413)
		root = _parse_xml_bytes(z.read(info), "FreeCAD document")
	if root.tag != "Document":
		raise UploadRejected("invalid_file", "The file is not a FreeCAD document.")
	types = {o.get("type", "") for o in root.iter("Object") if o.get("type")}
	if not types:
		raise UploadRejected("invalid_file", "The FreeCAD document contains no objects.")
	unsafe = sorted(t for t in types if any(d in t for d in FREECAD_DENY))
	if unsafe:
		raise UploadRejected("invalid_file", "Scripted or linked objects are not accepted: " + ", ".join(unsafe) + ".")
	unknown = sorted(t for t in types if not t.startswith(FREECAD_PREFIXES))
	if unknown:
		raise UploadRejected("invalid_file", "Unsupported object types: " + ", ".join(unknown) + ".")


def _check_dwsim_root(root) -> None:
	if root.tag != "DWSIM_Simulation_Data":
		raise UploadRejected("invalid_file", "The file is not a DWSIM simulation.")
	objs = root.find("SimulationObjects")
	types = [(o.findtext("Type") or "").strip() for o in (objs if objs is not None else [])]
	if not types:
		raise UploadRejected("invalid_file", "The flowsheet contains no objects.")
	bad = sorted({t.split(".")[-1] or "unknown" for t in types if t not in DWSIM_ALLOWED})
	if bad:
		raise UploadRejected("invalid_file", "Unsupported or unsafe flowsheet objects: " + ", ".join(bad) + ". Use standard streams and unit operations only.")
	pps = root.find("PropertyPackages")
	if any("CAPEOPEN" in (p.findtext("Type") or "").upper() for p in (pps if pps is not None else [])):
		raise UploadRejected("invalid_file", "CAPE-OPEN property packages are not supported.")
	scripts = root.find("ScriptItems")
	if scripts is not None and len(scripts):
		raise UploadRejected("invalid_file", "Flowsheets containing scripts are not accepted.")


# ── OpenFOAM cases ───────────────────────────────────────────────────────────

OF_REQUIRED = ("system/controlDict", "system/fvSchemes", "system/fvSolution", "0/U", "0/p")
OF_MAX_FILE = 20 * 1024 * 1024
# Constructs that compile or run code, load libraries or reach outside the case.
OF_DANGER = re.compile(
	r"#\s*(codeStream|calc|eval|includeEtc|includeFunc|includeModel)\b|\bcoded\w*|\bsystemCall\b|\bdynamicCode\b|^\s*libs\b|\blibs\s*\(",
	re.M,
)
OF_INCLUDE = re.compile(r"#\s*include(?:IfPresent)?\s+\"([^\"]*)\"")
OF_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def _openfoam_path_allowed(rel: PurePosixPath) -> bool:
	parts = rel.parts
	if any(p in ("..", "") or p.startswith(".") for p in parts):
		return False
	if len(parts) == 2 and parts[0] in ("0", "constant", "system"):
		return True
	return len(parts) == 3 and parts[:2] == ("constant", "polyMesh")


def _check_openfoam_case(path: Path) -> None:
	with _open_zip(path, "OpenFOAM case archive") as z:
		roots = {PurePosixPath(n).parent.parent for n in z.namelist() if n.endswith("system/controlDict")}
		if len(roots) != 1:
			raise UploadRejected("invalid_file", "The zip must contain exactly one OpenFOAM case (a folder with system/controlDict).")
		root = roots.pop()
		present: set[str] = set()
		for info in z.infolist():
			if info.is_dir():
				continue
			try:
				rel = PurePosixPath(info.filename).relative_to(root)
			except ValueError:
				continue
			if not _openfoam_path_allowed(rel):
				continue  # results, logs, processor folders… are ignored, never executed
			if info.file_size > OF_MAX_FILE:
				raise UploadRejected("file_too_large", f"{rel} is larger than {OF_MAX_FILE // 2**20} MB.", 413)
			data = z.read(info)
			if b"\0" in data:
				raise UploadRejected("invalid_file", f"{rel} is not a text file (binary files are not accepted).")
			text = OF_COMMENTS.sub(" ", data.decode("utf-8", errors="replace"))
			bad = OF_DANGER.search(text)
			if bad:
				raise UploadRejected("invalid_file", f"{rel} uses '{bad.group(0).strip()}', which is not allowed: no code, coded boundary conditions, function libraries or system calls.")
			for inc in OF_INCLUDE.findall(text):
				if inc.startswith("/") or ".." in inc or "$" in inc or "~" in inc:
					raise UploadRejected("invalid_file", f"{rel} includes '{inc}'; only files inside the case may be included.")
			present.add(rel.as_posix())
	missing = [f for f in OF_REQUIRED if f not in present]
	if "system/blockMeshDict" not in present and "constant/polyMesh/boundary" not in present:
		missing.append("system/blockMeshDict (or constant/polyMesh)")
	if missing:
		raise UploadRejected("invalid_file", "The case is missing: " + ", ".join(missing) + ".")
