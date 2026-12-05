"""Seeded helpers for building a case's world: the same seed always gives the same tables.

A case's world.py builds two variants of one world. `sample` is shown to the student; `hidden` is graded only.
The story's planted facts are the same in both (the statements name them), while the background rows, their
counts and the decoys differ, so a query that hard-codes the sample's answer gets the hidden data wrong.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import random
from dataclasses import dataclass, field
from typing import Any

# Fictional names only (docs/assessment/sql-game/sql-story-questions.md, risks): no real people, institutes or companies.
FIRST = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavna", "Chirag", "Deepa", "Dev", "Diya", "Farhan", "Gauri",
    "Harsh", "Ira", "Ishaan", "Jaya", "Kabir", "Kavya", "Lakshya", "Meera", "Mihir", "Naina", "Nikhil", "Ojas",
    "Pallavi", "Pranav", "Rhea", "Rohan", "Saanvi", "Sahil", "Tara", "Tanmay", "Uma", "Varun", "Vedika", "Yash",
    "Zoya", "Advait", "Charvi", "Eshan", "Hiya", "Kiaan", "Myra", "Neel", "Parth", "Riya", "Shaurya", "Trisha",
]
LAST = [
    "Agarwal", "Bose", "Chandra", "Desai", "Fernandes", "Ghosh", "Hegde", "Iyer", "Joshi", "Kapoor", "Kulkarni",
    "Menon", "Mishra", "Nair", "Pillai", "Rao", "Reddy", "Saxena", "Sen", "Shetty", "Sinha", "Thakur", "Verma",
]


def ts(d: dt.datetime | None) -> str:
    return "" if d is None else d.strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class Table:
    columns: list[str]
    rows: list[list[Any]] = field(default_factory=list)

    def add(self, *row: Any) -> None:
        if len(row) != len(self.columns):
            raise ValueError(f"row {row} has {len(row)} cells for {len(self.columns)} columns")
        self.rows.append(list(row))

    def csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(self.columns)
        for r in self.rows:
            w.writerow(["" if v is None else ts(v) if isinstance(v, dt.datetime) else v for v in r])
        return buf.getvalue()


class Rng(random.Random):
    """random.Random with a few helpers. Seeded from a string so a case's seeds read as words."""

    def __init__(self, seed: str) -> None:
        super().__init__(seed)
        self._names: set[str] = set()

    def name(self, taken: set[str] | None = None) -> str:
        """A full name not used before in this world (nor in `taken`)."""
        taken = taken or set()
        for _ in range(10_000):
            n = f"{self.choice(FIRST)} {self.choice(LAST)}"
            if n not in self._names and n not in taken:
                self._names.add(n)
                return n
        raise RuntimeError("ran out of names")

    def reserve(self, *names: str) -> None:
        """Names the story plants: background rows never reuse them."""
        self._names.update(names)

    def moment(self, start: dt.datetime, end: dt.datetime) -> dt.datetime:
        span = int((end - start).total_seconds())
        return start + dt.timedelta(seconds=self.randrange(span))

    def ip(self, prefix: str) -> str:
        return f"{prefix}.{self.randint(2, 250)}"
