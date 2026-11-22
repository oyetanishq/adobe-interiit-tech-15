"""Decode SvelteKit `__data.json` payloads (the `devalue` flattened format) into plain Python."""
from __future__ import annotations

from typing import Any

UNDEFINED, HOLE, NAN, POS_INF, NEG_INF, NEG_ZERO = -1, -2, -3, -4, -5, -6
_TAGS = {"Date", "Set", "Map", "RegExp", "Object", "BigInt", "null"}


def unflatten(values: list[Any]) -> Any:
    memo: dict[int, Any] = {}

    def hydrate(i: int) -> Any:
        if i == UNDEFINED or i == HOLE:
            return None
        if i == NAN:
            return float("nan")
        if i == POS_INF:
            return float("inf")
        if i == NEG_INF:
            return float("-inf")
        if i == NEG_ZERO:
            return 0.0
        if i in memo:
            return memo[i]
        v = values[i]
        if v is None or isinstance(v, (bool, int, float, str)):
            memo[i] = v
            return v
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in _TAGS:
                tag = v[0]
                if tag == "Date":
                    out = v[1]
                elif tag == "Set":
                    out = [hydrate(x) for x in v[1:]]
                elif tag == "Map":
                    out = {hydrate(v[j]): hydrate(v[j + 1]) for j in range(1, len(v), 2)}
                elif tag == "Object":
                    out = hydrate(v[1])
                elif tag == "BigInt":
                    out = int(v[1])
                else:
                    out = None
                memo[i] = out
                return out
            out_list: list[Any] = []
            memo[i] = out_list
            out_list.extend(hydrate(x) for x in v)
            return out_list
        if isinstance(v, dict):
            out_dict: dict[str, Any] = {}
            memo[i] = out_dict
            for k, x in v.items():
                out_dict[k] = hydrate(x)
            return out_dict
        return v

    return hydrate(0)


def sveltekit_data(payload: dict[str, Any]) -> list[Any]:
    """Return one hydrated object per route node (None for nodes without data)."""
    out = []
    for node in payload.get("nodes", []):
        if node and node.get("type") == "data" and isinstance(node.get("data"), list):
            out.append(unflatten(node["data"]))
        else:
            out.append(None)
    return out


def first_data(payload: dict[str, Any]) -> dict[str, Any] | None:
    for n in sveltekit_data(payload):
        if isinstance(n, dict):
            return n
    return None
