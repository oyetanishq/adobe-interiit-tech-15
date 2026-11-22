import json

import kb.texts as texts
from conftest import ev
from kb.normalise import Matcher
from kb.texts import claims_to_evidence, documents_problems, fetch_documents, squeeze, text_path, to_text

DOCS = [
    {"document_id": "guide_a", "source_id": "guides", "goal_id": "dev", "title": "Guide A", "url": "https://example.org/a", "direct_for": ["dev_entry"], "level_scale": "selection"},
    {"document_id": "guide_b", "source_id": "guides", "goal_id": "dev", "title": "Guide B", "url": "https://example.org/b"},
    {"document_id": "syllabus", "source_id": "curric", "goal_id": "dev", "title": "Syllabus", "url": "https://example.org/s"},
]
MATCHER = Matcher({"dsa": "Data structures and algorithms", "web": "Web"}, {("dev", "algorithms"): ("dsa",), ("dev", "full stack"): ("dsa", "web"), ("dev", "teamwork"): ("ignore",)})


def write(raw, document_id, text):
    path = text_path(raw, document_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_a_claim_becomes_evidence_only_if_its_quote_is_in_the_saved_document(tmp_path):
    write(tmp_path, "guide_a", "We test coding.\nExpect questions on   algorithms\nand full stack work. Teamwork matters.")
    claims = [
        {"document_id": "guide_a", "phrase": "algorithms", "stance": "requires", "quote": "Expect questions on algorithms and full stack work."},
        {"document_id": "guide_a", "phrase": "full stack", "stance": "prefers", "quote": "full stack work"},
        {"document_id": "guide_a", "phrase": "teamwork", "quote": "Teamwork matters."},
        {"document_id": "guide_a", "phrase": "kubernetes", "quote": "We test coding."},
        {"document_id": "guide_a", "phrase": "algorithms", "quote": "Expect questions on graphs"},
        {"document_id": "guide_b", "phrase": "algorithms", "quote": "anything"},
        {"document_id": "syllabus", "phrase": "algorithms", "quote": "anything"},
        {"document_id": "guide_a", "phrase": "algorithms", "stance": "loves", "quote": "We test coding."},
    ]
    records, report = claims_to_evidence("guides", claims, DOCS, tmp_path, MATCHER)
    assert [(e.evidence_id, e.skill_id, e.stance, e.level, e.level_scale) for e in records] == [
        ("guide_a:1", "dsa", "requires", "requires", "selection"),  # the document's scale turns the stance into a level signal
        ("guide_a:2:dsa", "dsa", "prefers", "prefers", "selection"),
        ("guide_a:2:web", "web", "prefers", "prefers", "selection"),
    ]
    first = records[0]
    assert (first.source_id, first.goal_id, first.variants, first.direct_for, first.verified) == ("guides", "dev", (), ("dev_entry",), True)
    assert (first.document_id, first.locator, first.quote) == ("guide_a", "Guide A", "Expect questions on algorithms and full stack work.")
    assert report["rejected"] == [
        "claim 5: the quote is not in guide_a: 'Expect questions on graphs'",
        "claim 6: the text of guide_b is not on disk",
        "claim 7: document syllabus is not pinned for guides",
        "claim 8: stance loves is not one of requires, prefers, mentions, absent",
    ]
    assert (report["ignored"], report["unmatched_phrases"], report["documents"]) == (1, ["kubernetes"], ["guide_a"])
    assert squeeze(" a\n  b ") == "a b"


def test_pinned_documents_are_checked_against_goals_and_registry(inputs):
    bad = DOCS + [{"document_id": "guide_a", "source_id": "nowhere", "goal_id": "mars", "url": "x", "direct_for": ["civil_exam"]}]
    assert documents_problems(DOCS, inputs) == []
    assert documents_problems(bad, inputs) == [
        "documents.json: guide_a is listed twice",
        "documents.json: guide_a names the source nowhere, which is not in the registry",
        "documents.json: guide_a names the goal mars, which is not in goals.json",
        "documents.json: guide_a lists civil_exam, which is not a variant of mars",
    ]


def test_a_document_is_fetched_once_and_a_supplied_text_is_kept(tmp_path, monkeypatch):
    class Page:
        headers = {"content-type": "text/html"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"<html><style>x{}</style><body><h1>Topics</h1><p>Data structures</p><script>var a;</script></body></html>"

    def opener(request, timeout):
        if request.full_url.endswith("/b"):
            raise OSError("blocked")
        return Page()

    monkeypatch.setattr(texts.urllib.request, "urlopen", opener)
    write(tmp_path, "syllabus", "Put here by hand.")
    out = {m["document_id"]: m for m in fetch_documents(DOCS, tmp_path, {}, today="2026-01-01")}
    assert text_path(tmp_path, "guide_a").read_text() == "Topics\nData structures"  # tags, styles and scripts are dropped
    assert (out["guide_a"]["how"], out["guide_a"]["fetched_at"], out["guide_a"]["characters"]) == ("fetched", "2026-01-01", 22)
    assert out["guide_b"]["missing"] == "OSError: blocked" and not text_path(tmp_path, "guide_b").exists()
    assert out["syllabus"]["how"] == "supplied" and len(out["syllabus"]["sha256"]) == 64
    again = {m["document_id"]: m for m in fetch_documents(DOCS[:1], tmp_path, out, today="2027-07-07")}
    assert (again["guide_a"]["how"], again["guide_a"]["fetched_at"]) == ("fetched", "2026-01-01")  # not fetched a second time
    assert to_text(b"<p>a</p><noscript>b</noscript>", "text/html") == "a"
