"""Robust extraction of JSON objects from model output.

Reasoning models (gpt-oss, deepseek-r1, qwen-thinking) emit `<reasoning>` blocks
and sometimes wrap the JSON in an extra object. Neither is valid JSON, so we
strip the former and scan for balanced objects to find the real payload.
"""

from __future__ import annotations

import json
import re

REASONING_RE = re.compile(
    r"<(reasoning|thinking|analysis|thought)>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
OPEN_REASONING_RE = re.compile(
    r"^\s*<(reasoning|thinking|analysis|thought)>.*$",
    re.DOTALL | re.IGNORECASE,
)
FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)

PAYLOAD_KEYS = ("ops", "profile_patch")
PROFILE_KEYS = ("life_context", "communication_style", "autonomy")


def strip_reasoning(text: str) -> str:
    """Remove closed reasoning blocks; drop an unterminated block at the start."""
    if not text:
        return ""
    cleaned = REASONING_RE.sub("", text)
    if re.search(r"<(reasoning|thinking|analysis|thought)>", cleaned, re.IGNORECASE):
        # Unterminated tag: keep whatever follows the last closing tag, else the
        # text after the tag itself.
        cleaned = OPEN_REASONING_RE.sub("", cleaned)
    return cleaned.strip()


OPEN_TAGS = ("<reasoning>", "<thinking>", "<analysis>", "<thought>")
_MAX_OPEN_TAG = max(len(tag) for tag in OPEN_TAGS)


class ReasoningStreamFilter:
    """Incrementally hides <reasoning>…</reasoning> blocks while streaming."""

    def __init__(self) -> None:
        self.pending = ""
        self.tag: str | None = None

    def _next_open(self) -> tuple[int, str] | None:
        lowered = self.pending.lower()
        best: tuple[int, str] | None = None
        for tag in OPEN_TAGS:
            position = lowered.find(tag)
            if position != -1 and (best is None or position < best[0]):
                best = (position, tag)
        return best

    def feed(self, chunk: str) -> str:
        self.pending += chunk
        visible: list[str] = []

        while True:
            if self.tag is None:
                found = self._next_open()
                if found is None:
                    keep = _MAX_OPEN_TAG - 1
                    if len(self.pending) > keep:
                        visible.append(self.pending[:-keep])
                        self.pending = self.pending[-keep:]
                    break
                position, tag = found
                visible.append(self.pending[:position])
                self.pending = self.pending[position + len(tag) :]
                self.tag = tag
                continue

            closing = "</" + self.tag[1:]
            position = self.pending.lower().find(closing)
            if position == -1:
                keep = len(closing) - 1
                if len(self.pending) > keep:
                    self.pending = self.pending[-keep:]
                break
            self.pending = self.pending[position + len(closing) :]
            self.tag = None

        return "".join(visible)

    def flush(self) -> str:
        """Emit buffered text, discarding an unterminated reasoning block."""
        if self.tag is not None:
            self.pending = ""
            return ""
        tail, self.pending = self.pending, ""
        return tail


def _balanced_objects(text: str) -> list[str]:
    """Every balanced {...} substring, innermost candidates included."""
    found: list[str] = []
    for start, char in enumerate(text):
        if char != "{":
            continue
        depth = 0
        in_string = False
        escaped = False
        for end in range(start, len(text)):
            current = text[end]
            if in_string:
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == '"':
                    in_string = False
                continue
            if current == '"':
                in_string = True
            elif current == "{":
                depth += 1
            elif current == "}":
                depth -= 1
                if depth == 0:
                    found.append(text[start : end + 1])
                    break
    return found


def extract_json_object(text: str) -> dict | None:
    if not text or not text.strip():
        return None

    cleaned = strip_reasoning(text)
    candidates: list[str] = [match.group(1).strip() for match in FENCE_RE.finditer(cleaned)]
    candidates.append(cleaned)
    candidates.extend(sorted(_balanced_objects(cleaned), key=len))

    def parsed():
        for candidate in candidates:
            try:
                data = json.loads(candidate)
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
            if isinstance(data, dict):
                yield data

    # Prefer the consolidation envelope, then a profile payload, then anything.
    for keys in (PAYLOAD_KEYS, PROFILE_KEYS):
        for data in parsed():
            if any(key in data for key in keys):
                return data

    for data in parsed():
        return data

    return None
