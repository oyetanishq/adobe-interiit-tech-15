from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any


class DiskCache:
    """Tiny content-addressed cache. Keeps re-runs fast, deterministic and cheap.
    HTTP entries carry a sidecar with the fetch date and sha256 so provenance survives cache hits."""

    def __init__(self, root: Path, enabled: bool = True):
        self.root = root
        self.enabled = enabled
        for bucket in ("http", "llm", "search"):
            (root / bucket).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(*parts: str) -> str:
        h = hashlib.sha256()
        for p in parts:
            h.update(p.encode("utf-8", "ignore"))
            h.update(b"\x00")
        return h.hexdigest()

    def _path(self, bucket: str, key: str, ext: str) -> Path:
        return self.root / bucket / f"{key}.{ext}"

    def get_bytes(self, bucket: str, key: str) -> tuple[bytes, dict[str, str]] | None:
        p = self._path(bucket, key, "bin")
        if self.enabled and p.exists():
            meta_p = self._path(bucket, key, "meta.json")
            meta = json.loads(meta_p.read_text("utf-8")) if meta_p.exists() else {}
            data = p.read_bytes()
            meta.setdefault("sha256", hashlib.sha256(data).hexdigest())
            meta.setdefault("fetched_at", date.today().isoformat())
            return data, meta
        return None

    def put_bytes(self, bucket: str, key: str, data: bytes, url: str) -> dict[str, str]:
        meta = {"url": url, "fetched_at": date.today().isoformat(), "sha256": hashlib.sha256(data).hexdigest()}
        self._path(bucket, key, "bin").write_bytes(data)
        self._path(bucket, key, "meta.json").write_text(json.dumps(meta), "utf-8")
        return meta

    def drop_bytes(self, bucket: str, key: str) -> None:
        """Forget a stored response, e.g. a page that came back 200 but was not what we asked for."""
        for ext in ("bin", "meta.json"):
            self._path(bucket, key, ext).unlink(missing_ok=True)

    def get_json(self, bucket: str, key: str) -> Any | None:
        p = self._path(bucket, key, "json")
        if self.enabled and p.exists():
            try:
                return json.loads(p.read_text("utf-8"))
            except json.JSONDecodeError:
                return None
        return None

    def put_json(self, bucket: str, key: str, data: Any) -> None:
        self._path(bucket, key, "json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
