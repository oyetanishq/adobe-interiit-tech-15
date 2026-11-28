"""Facts: named, unit-converted values derived from an extracted model.

A facts module turns the raw normalized ``model.json`` produced by an extractor
into a flat ``{name: value}`` dict that challenge rubrics reference. Optional
``<name>.detail`` entries carry human-readable evidence used in explanations.

Units are fixed per fact and encoded in the name where ambiguous
(``*_c`` = °C, ``*_kpa``, ``*_kg_h``, ``*_kmol_h``, ``*_kw``, ``*_mm``, ``*_mm3``).
"""

from __future__ import annotations

import inspect

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
	from grader_core.challenges import LoadedChallenge

FactsFn = Callable[..., dict[str, Any]]  # (model, challenge: LoadedChallenge | None) -> facts


@dataclass(frozen=True)
class FactsModule:
	name: str
	software: str
	provides: frozenset[str]
	compute: FactsFn

	def __call__(self, model: dict[str, Any], challenge: "LoadedChallenge | None" = None) -> dict[str, Any]:
		return self.compute(model, challenge)


FACTS: dict[str, FactsModule] = {}


def sentence(parts: list[str]) -> str:
	"""Join problem fragments into one sentence without lowercasing names."""
	text = "; ".join(parts)
	return (text[:1].upper() + text[1:] + ".") if text else ""


def register(name: str, software: str, provides: set[str]) -> Callable[[FactsFn], FactsFn]:
	def deco(fn: FactsFn) -> FactsFn:
		takes_challenge = len(inspect.signature(fn).parameters) >= 2
		compute = fn if takes_challenge else (lambda model, _challenge=None: fn(model))
		FACTS[name] = FactsModule(name=name, software=software, provides=frozenset(provides), compute=compute)
		return fn

	return deco


# Register built-in modules.
from grader_core.facts import code as _code  # noqa: E402,F401
from grader_core.facts import dwsim as _dwsim  # noqa: E402,F401
from grader_core.facts import freecad as _freecad  # noqa: E402,F401
from grader_core.facts import notebook as _notebook  # noqa: E402,F401
from grader_core.facts import openfoam as _openfoam  # noqa: E402,F401
from grader_core.facts import sql as _sql  # noqa: E402,F401
