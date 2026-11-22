"""Step 2 for text sources: claims with a quoted span, checked against the saved document.

A claim says that a document supports a skill, and quotes the words that say so. Whoever
wrote the claim (a model, or a person), code accepts it only if the quote is found in the
saved text of the document. The documents to read are pinned in taxonomy/documents.json.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import urllib.request
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from .evidence import Evidence
from .normalise import Matcher
from .profiles import STANCES

DOCUMENTS_FILE = "documents.json"
USER_AGENT = "kb-document-fetch/0.1"


def load_documents(folder: Path) -> list[dict]:
    path = folder / DOCUMENTS_FILE
    return json.loads(path.read_text()).get("documents", []) if path.exists() else []


def documents_problems(documents: list[dict], inputs) -> list[str]:
    out, seen = [], set()
    owner = {v.variant_id: v.goal_id for v in inputs.variants}
    for d in documents:
        where = f"{DOCUMENTS_FILE}: {d.get('document_id')}"
        if d.get("document_id") in seen:
            out.append(f"{where} is listed twice")
        seen.add(d.get("document_id"))
        if d.get("source_id") not in inputs.sources:
            out.append(f"{where} names the source {d.get('source_id')}, which is not in the registry")
        if d.get("goal_id") not in inputs.goal_ids:
            out.append(f"{where} names the goal {d.get('goal_id')}, which is not in goals.json")
        for v in d.get("direct_for", []) + d.get("variants", []):
            if owner.get(v) != d.get("goal_id"):
                out.append(f"{where} lists {v}, which is not a variant of {d.get('goal_id')}")
    return out


def squeeze(text: str) -> str:
    """Whitespace runs become one space, so a quote survives line breaks in the saved text."""
    return " ".join(text.split())


# ---- getting the text of a document ----


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def to_text(body: bytes, content_type: str) -> str:
    if "pdf" in content_type or body[:5] == b"%PDF-":
        import logging

        from pypdf import PdfReader  # only needed when a document is a PDF

        logging.getLogger("pypdf").setLevel(logging.ERROR)  # it warns about every loose object in a scanned file

        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(body)).pages)
    parser = _Text()
    parser.feed(body.decode("utf-8", errors="replace"))
    return "\n".join(parser.parts)


def text_path(raw: Path, document_id: str) -> Path:
    return raw / "documents" / f"{document_id}.txt"


def fetch_documents(documents: list[dict], raw: Path, known: dict[str, dict], today: str | None = None) -> list[dict]:
    """Save the text of every pinned document that is not on disk yet, and list each one for
    the manifest. A text file that someone put there by hand (a page that cannot be fetched by
    a script) is kept and recorded as supplied."""
    out = []
    for d in documents:
        path = text_path(raw, d["document_id"])
        before = known.get(d["document_id"], {})
        how, fetched_at = before.get("how", "supplied"), before.get("fetched_at")
        if not path.exists():
            try:
                request = urllib.request.Request(d["url"], headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=60) as response:
                    text = to_text(response.read(), response.headers.get("content-type", ""))
            except Exception as err:  # noqa: BLE001 - a page that will not load is reported, not fatal
                out.append({"document_id": d["document_id"], "source_id": d["source_id"], "url": d["url"], "missing": f"{type(err).__name__}: {err}"})
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            how, fetched_at = "fetched", today or date.today().isoformat()
        text = path.read_text()
        out.append(
            {
                "document_id": d["document_id"],
                "source_id": d["source_id"],
                "url": d["url"],
                "file": f"documents/{path.name}",
                "how": how,
                "characters": len(text),
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "fetched_at": fetched_at or date.fromtimestamp(path.stat().st_mtime).isoformat(),
            }
        )
    return out


# ---- claims to evidence ----


def read_claims(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def claims_to_evidence(source_id: str, claims: list[dict], documents: list[dict], raw: Path, matcher: Matcher) -> tuple[list[Evidence], dict]:
    """Evidence for the claims whose quote is in the saved document and whose phrase is a known
    skill. Everything else is listed in the report with the reason."""
    by_id = {d["document_id"]: d for d in documents if d["source_id"] == source_id}
    texts: dict[str, str | None] = {}
    records: list[Evidence] = []
    rejected, unmatched, ignored = [], [], 0
    for number, claim in enumerate(claims, start=1):
        doc = by_id.get(claim.get("document_id"))
        where = f"claim {number}"
        if doc is None:
            rejected.append(f"{where}: document {claim.get('document_id')} is not pinned for {source_id}")
            continue
        if doc["document_id"] not in texts:
            path = text_path(raw, doc["document_id"])
            texts[doc["document_id"]] = squeeze(path.read_text()) if path.exists() else None
        text = texts[doc["document_id"]]
        quote, stance = squeeze(claim.get("quote") or ""), claim.get("stance", "requires")
        if text is None:
            rejected.append(f"{where}: the text of {doc['document_id']} is not on disk")
        elif not quote or quote not in text:
            rejected.append(f"{where}: the quote is not in {doc['document_id']}: {quote[:60]!r}")
        elif stance not in STANCES:
            rejected.append(f"{where}: stance {stance} is not one of {', '.join(STANCES)}")
        else:
            found = matcher.match(doc["goal_id"], claim["phrase"])
            if found is None:
                unmatched.append(claim["phrase"])
            elif not found:
                ignored += 1
            for skill_id in found or ():
                records.append(
                    Evidence(
                        evidence_id=f"{doc['document_id']}:{number}" + (f":{skill_id}" if len(found) > 1 else ""),
                        source_id=source_id,
                        goal_id=doc["goal_id"],
                        skill_id=skill_id,
                        stance=stance,
                        variants=tuple(claim.get("variants") or doc.get("variants") or ()),
                        direct_for=tuple(doc.get("direct_for") or ()),
                        level=claim.get("level") or (stance if doc.get("level_scale") else None),
                        level_scale=claim.get("level_scale") or (doc.get("level_scale") if not claim.get("level") else None),
                        document_id=doc["document_id"],
                        locator=claim.get("locator") or doc.get("title", ""),
                        quote=quote,
                        phrase=claim["phrase"],
                        verified=True,  # code found the quote in the saved text
                    )
                )
    report = {
        "source_id": source_id,
        "documents": sorted({r.document_id for r in records}),
        "claims": len(claims),
        "evidence_records": len(records),
        "ignored": ignored,
        "rejected": rejected,
        "unmatched_phrases": sorted(set(unmatched)),
    }
    return records, report
