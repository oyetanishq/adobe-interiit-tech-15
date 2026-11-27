"""Minimal, dependency-free readers for OpenFOAM ASCII files (stdlib only).

- ``parse_dict(text)``: OpenFOAM dictionary text (as printed by ``foamDictionary -expand``,
  i.e. without macros) → nested Python dicts. Values are kept as strings, except
  ``uniform`` scalars/vectors which become numbers/lists. Large ``nonuniform`` lists are
  replaced by a short marker; use ``read_field_values`` for those.
- ``read_internal_field(path)``: the internalField of a volScalarField/volVectorField as a
  list of floats or [x, y, z] lists.
- ``read_patch_values(path, patch)``: a patch's ``value`` list (e.g. face fluxes in ``phi``).
"""

from __future__ import annotations

import re
from pathlib import Path

_TOKEN = re.compile(r"""
	(?P<ws>\s+) |
	(?P<comment>//[^\n]*|/\*.*?\*/) |
	(?P<string>"(?:[^"\\]|\\.)*") |
	(?P<punct>[{}();\[\]]) |
	(?P<word>[^\s{}();\[\]"]+)
""", re.X | re.S)


def _tokens(text: str):
	for m in _TOKEN.finditer(text):
		kind = m.lastgroup
		if kind in ("ws", "comment"):
			continue
		yield kind, m.group()


def _num(s: str):
	try:
		return float(s)
	except ValueError:
		return None


def parse_dict(text: str) -> dict:
	toks = list(_tokens(text))
	pos = 0

	def value_until_semicolon() -> object:
		nonlocal pos
		parts: list[str] = []
		depth = 0
		while pos < len(toks):
			kind, tok = toks[pos]
			if tok == ";" and depth == 0:
				pos += 1
				break
			if tok in "([":
				depth += 1
			elif tok in ")]":
				depth -= 1
			parts.append(tok)
			pos += 1
		return _interpret(parts)

	def block() -> dict:
		nonlocal pos
		out: dict = {}
		while pos < len(toks):
			kind, tok = toks[pos]
			if tok == "}":
				pos += 1
				return out
			key = tok.strip('"')
			pos += 1
			if pos < len(toks) and toks[pos][1] == "{":
				pos += 1
				out[key] = block()
			else:
				out[key] = value_until_semicolon()
		return out

	return block()


def _interpret(parts: list[str]) -> object:
	if not parts:
		return ""
	if parts[0] == "uniform":
		rest = parts[1:]
		if rest and rest[0] == "(":
			nums = [_num(t) for t in rest[1:-1]]
			return {"uniform": nums} if all(n is not None for n in nums) else {"uniform": " ".join(rest)}
		n = _num(rest[0]) if rest else None
		return {"uniform": n if n is not None else " ".join(rest)}
	if parts[0] == "nonuniform":
		return {"nonuniform": True}
	if len(parts) == 1:
		n = _num(parts[0])
		return n if n is not None else parts[0]
	if parts[0] == "[" :  # dimensions
		return " ".join(parts)
	return " ".join(parts)


_LIST_HEAD = re.compile(r"\s*(?:List<(scalar|vector)>\s*)?(\d+)\s*\(", re.S)
_VEC = re.compile(r"\(\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s*\)")


def _read_list(text: str, start: int, kind: str | None):
	m = _LIST_HEAD.match(text, start)
	if not m:
		return None
	kind = m.group(1) or kind
	count = int(m.group(2))
	body_start = m.end()
	if kind == "vector" or (kind is None and text[body_start:body_start + 50].lstrip().startswith("(")):
		vals = [[float(a), float(b), float(c)] for a, b, c in _VEC.findall(text, body_start, _matching_paren(text, body_start - 1))]
	else:
		end = _matching_paren(text, body_start - 1)
		vals = [float(x) for x in text[body_start:end].split()]
	return vals if len(vals) == count else vals[:count]


def _matching_paren(text: str, open_idx: int) -> int:
	depth = 0
	for i in range(open_idx, len(text)):
		ch = text[i]
		if ch == "(":
			depth += 1
		elif ch == ")":
			depth -= 1
			if depth == 0:
				return i
	return len(text)


def read_internal_field(path: Path):
	"""Returns (kind, values) where values is a list (nonuniform) or a single value (uniform)."""
	text = Path(path).read_text()
	m = re.search(r"internalField\s+(uniform|nonuniform)\s+", text)
	if not m:
		return None
	if m.group(1) == "uniform":
		rest = text[m.end():text.index(";", m.end())].strip()
		if rest.startswith("("):
			return [float(x) for x in rest.strip("()").split()]
		return float(rest)
	kind_m = re.match(r"List<(scalar|vector)>", text[m.end():])
	return _read_list(text, m.end(), kind_m.group(1) if kind_m else None)


def read_patch_values(path: Path, patch: str):
	"""Face values of one patch (``value`` entry); None if the patch writes no values."""
	text = Path(path).read_text()
	bf = text.find("boundaryField")
	m = re.search(r"\b" + re.escape(patch) + r"\s*\{", text[bf:]) if bf >= 0 else None
	if not m:
		return None
	start = bf + m.end()
	end = start
	depth = 1
	while end < len(text) and depth:
		depth += {"{": 1, "}": -1}.get(text[end], 0)
		end += 1
	block = text[start:end]
	v = re.search(r"\bvalue\s+(uniform|nonuniform)\s+", block)
	if not v:
		return None
	if v.group(1) == "uniform":
		rest = block[v.end():block.index(";", v.end())].strip()
		return [float(x) for x in rest.strip("()").split()] if rest.startswith("(") else float(rest)
	kind_m = re.match(r"List<(scalar|vector)>", block[v.end():])
	return _read_list(block, v.end(), kind_m.group(1) if kind_m else None)
