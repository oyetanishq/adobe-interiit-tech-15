"""Discovery sources. Each returns `Candidate`s; enrichment turns them into `Resource`s."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Candidate:
    provider: str                 # nptel | mit_ocw | ossu | web
    url: str
    title: str
    source_url: str               # page/API the metadata came from
    discovery: str
    description: str = ""
    instructors: list[str] = field(default_factory=list)
    institution: str | None = None
    hours_hint: float | None = None
    licence: str = "unknown"
    credit_eligible: bool = False
    kind_hint: str | None = None
    format_hint: str | None = None
    skill_hints: list[str] = field(default_factory=list)   # skill ids guessed by the source
    extra: dict[str, Any] = field(default_factory=dict)    # provider-specific payload for module building


@dataclass
class Link:
    """One found link for a skill (link curation, see links.py).

    The metadata fields hold whatever the source returned with the result, for re-ranking later. A field stays
    empty when the source does not give it; nothing is estimated except `year` for YouTube ("2 years ago")."""
    url: str
    title: str
    source: str                   # web | youtube | mit | nptel | wikipedia | books
    kind: str = ""                # video | playlist | course | book | reference | pdf | repo | article; "" = decide from the url
    query: str = ""               # the search that returned it
    description: str = ""         # the source's own snippet or summary
    author: str = ""              # channel, instructors, book authors, or professor and institute
    year: int | None = None       # year published
    duration_min: int | None = None
    views: int | None = None      # meaning differs by source: compare within one source only
    rating: float | None = None
    rating_count: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)   # everything else the source returned
    source_rank: int = 0          # position in the source's own result list, 1 = first
    hits: int = 1                 # how many result lists returned this url
