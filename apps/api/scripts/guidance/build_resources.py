"""Build data/knowledge_base/guidance/resources.csv and the guidance rows of data/sources.csv
(docs/guidance-goals/README.md, "Collecting it with the crawler").

Input: the link crawler's output (../adobe-final-boss/data-crawl, `datacrawl --variant ... --out out/guidance`), which
keeps whatever a search returned. PICKS below is the hand curation: 2-3 links per skill area, chosen from the crawl's
shortlist (NPTEL / MIT first, then a well-known channel, a standard book, a Wikipedia article that names the area
itself). OFFICIAL is collected by hand from the bodies' own pages. Re-run after changing either:

    uv run python scripts/guidance/build_resources.py <crawl>/out/guidance/links/skill_links.csv

It rewrites resources.csv and replaces every `Guidance resource` / `Exam milestone` row of data/sources.csv.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
KB = ROOT / "data" / "knowledge_base" / "guidance"
SOURCES = ROOT / "data" / "sources.csv"
FETCHED = "2026-12-06"

# skill area -> [(url, note)], in the order shown
PICKS: dict[str, list[tuple[str, str]]] = {
    # UPSC CSE
    "indian_history_culture": [
        ("https://www.youtube.com/watch?v=eHEv5aF5td8", "Ancient history; the channel has medieval and modern in the same style"),
        ("https://www.youtube.com/watch?v=sf2Mya3-A-M", "Ancient history in one sitting, for revision"),
    ],
    "world_history": [
        ("https://www.youtube.com/watch?v=UiXuBmBaNeA", ""),
        ("https://www.youtube.com/watch?v=qVC1Xd2p5rs", "Revision"),
    ],
    "indian_society": [
        ("https://nptel.ac.in/courses/109106204", ""),
        ("https://nptel.ac.in/courses/109103022", ""),
        ("https://www.youtube.com/watch?v=MkVxkhnTTCQ", "How to approach the GS1 society questions"),
    ],
    "geography": [
        ("https://www.youtube.com/watch?v=D0kAWdQjkWc", "Covers the NCERT geography books, Classes 6 to 12"),
        ("https://www.youtube.com/watch?v=QCJEHC9GafE", "Physical geography of India"),
    ],
    "indian_polity_constitution": [
        ("https://www.youtube.com/watch?v=iSc23xf52U4", ""),
        ("https://www.youtube.com/watch?v=KWgnspCYj-8", "Prelims-oriented"),
    ],
    "governance_social_justice": [
        ("https://www.youtube.com/watch?v=y23ibtDB8tk", ""),
        ("https://www.youtube.com/watch?v=qmpiLdTwZkU", ""),
    ],
    "international_relations": [
        ("https://nptel.ac.in/courses/109106932", ""),
        ("https://www.youtube.com/watch?v=9YlPXpRpMPM", "Mains-oriented overview"),
        ("https://openlibrary.org/works/OL1887437W", "A standard textbook"),
    ],
    "indian_economy": [
        ("https://nptel.ac.in/courses/109104184", ""),
        ("https://openlibrary.org/works/OL26420546W", "A book many aspirants use"),
        ("https://openlibrary.org/works/OL5583750W", ""),
    ],
    "science_technology_awareness": [
        ("https://www.youtube.com/watch?v=4JH8U0f-HtY", "In Hindi"),
        ("https://www.youtube.com/watch?v=7IF6pAeBBa0", "Prelims-oriented"),
    ],
    "environment_ecology": [
        ("https://nptel.ac.in/courses/122102006", ""),
        ("https://nptel.ac.in/courses/127106004", ""),
        ("https://www.youtube.com/watch?v=v58D2t17Qv8", "Prelims-oriented"),
    ],
    "internal_security": [
        ("https://www.youtube.com/watch?v=smzJC7u-ykk", ""),
        ("https://www.youtube.com/watch?v=7aBj8EKEmTY", "Revision"),
    ],
    "disaster_management": [
        ("https://www.youtube.com/watch?v=qFpQCrAn4Og", ""),
        ("https://openlibrary.org/works/OL16986626W", "A textbook, for depth"),
    ],
    "ethics_integrity": [
        ("https://www.youtube.com/watch?v=hPGz-XBfVbM", ""),
        ("https://openlibrary.org/works/OL20117282W", ""),
    ],
    "current_affairs": [
        ("https://pib.gov.in/", "The government's own press releases"),
        ("https://prsindia.org/", "Plain summaries of bills and policy"),
    ],
    "aptitude": [
        ("https://upsc.gov.in/previous-exam-details/", "UPSC's past papers, CSAT included: practise on the real thing"),
        ("https://www.youtube.com/watch?v=iARTYaUd-gg", "Logical reasoning practice"),
    ],
    "essay_writing": [
        ("https://www.youtube.com/watch?v=CEoJfQt4TEE", ""),
        ("https://www.youtube.com/watch?v=VnigBrj97Bs", "How a top scorer approached the essay"),
    ],
    "answer_writing": [
        ("https://www.youtube.com/watch?v=iFKjN4mm4g8", ""),
        ("https://www.youtube.com/watch?v=vPySZ4h4MKU", ""),
    ],
    "interview_communication": [
        ("https://www.youtube.com/watch?v=eyI5WkbSckI", "A full mock interview"),
        ("https://openlibrary.org/works/OL15184542W", ""),
    ],
    # Startup
    "customer_discovery": [
        ("https://www.youtube.com/watch?v=OTkP2JDeGWM", ""),
        ("https://en.wikipedia.org/wiki/Customer_development", ""),
        ("https://openlibrary.org/works/OL24510436W", ""),
    ],
    "market_analysis": [
        ("https://www.youtube.com/watch?v=kFM72UJhW8s", ""),
        ("https://en.wikipedia.org/wiki/Market_research", ""),
    ],
    "business_model_design": [
        ("https://www.youtube.com/watch?v=QoAOzMTLP5s", ""),
        ("https://en.wikipedia.org/wiki/Business_model_canvas", ""),
    ],
    "mvp_development": [
        ("https://learn.mit.edu/courses/course-v1:MITxT+LaunchX", ""),
        ("https://www.youtube.com/watch?v=YwEEV0wHnaA", ""),
        ("https://en.wikipedia.org/wiki/Minimum_viable_product", ""),
    ],
    "programming": [
        ("https://nptel.ac.in/courses/106107574", ""),
        ("https://www.youtube.com/watch?v=zOjov-2OZ0E", ""),
    ],
    "hardware_prototyping": [
        ("https://www.youtube.com/watch?v=33bm9ssnuuM", ""),
        ("https://www.youtube.com/watch?v=R7WgWRskPbA", ""),
        ("https://en.wikipedia.org/wiki/Rapid_prototyping", ""),
    ],
    "technology_commercialisation": [
        ("https://nptel.ac.in/courses/110101927", ""),
        ("https://www.youtube.com/watch?v=zg_YhoUSKbk", ""),
        ("https://en.wikipedia.org/wiki/Technology_readiness_level", "The scale deep-tech funders use"),
    ],
    "product_strategy": [
        ("https://www.youtube.com/watch?v=ebwo_BX_VtU", ""),
        ("https://en.wikipedia.org/wiki/Product_strategy", ""),
    ],
    "product_analytics": [
        ("https://www.youtube.com/watch?v=N-Igkw7__z0", ""),
        ("https://www.youtube.com/watch?v=DSV-vuvmIro", "A worked metrics problem"),
    ],
    "go_to_market": [
        ("https://www.youtube.com/watch?v=rqi-n0hA4uo", ""),
        ("https://learn.mit.edu/courses/course-v1:MITxT+Bootcamp3", ""),
        ("https://en.wikipedia.org/wiki/Go-to-market_strategy", ""),
    ],
    "marketing": [
        ("https://www.youtube.com/watch?v=sR-qL7QdVZQ", ""),
        ("https://www.youtube.com/watch?v=qwnw1qfPU4Y", ""),
        ("https://en.wikipedia.org/wiki/Marketing", ""),
    ],
    "digital_marketing": [
        ("https://nptel.ac.in/courses/110105920", ""),
        ("https://nptel.ac.in/courses/110106002", ""),
    ],
    "sales": [
        ("https://www.youtube.com/watch?v=StVqS0jD7Ls", ""),
        ("https://www.youtube.com/watch?v=VMoN3o786ms", "B2B selling"),
    ],
    "negotiation": [
        ("https://ocw.mit.edu/courses/15-393-nuts-and-bolts-of-new-ventures-january-iap-2025/resources/ocw_15393_session4-part2_mp4/", ""),
        ("https://nptel.ac.in/courses/110105090", ""),
        ("https://en.wikipedia.org/wiki/Negotiation", ""),
    ],
    "unit_economics": [
        ("https://www.youtube.com/watch?v=AMKgcBzK7cg", ""),
        ("https://www.youtube.com/watch?v=fdD4y4Civp4", ""),
    ],
    "budgeting_forecasting": [
        ("https://www.youtube.com/watch?v=GjxhDo9luh8", "Builds the model in a spreadsheet"),
        ("https://en.wikipedia.org/wiki/Financial_forecast", ""),
    ],
    "financial_accounting": [
        ("https://nptel.ac.in/courses/110101131", ""),
        ("https://learn.mit.edu/courses/course-v1:MITxT+15.516x", ""),
    ],
    "fundraising": [
        ("https://www.youtube.com/watch?v=zBUhQPPS9AY", ""),
        ("https://openlibrary.org/works/OL20027583W", ""),
    ],
    "grant_funding": [
        ("https://seedfund.startupindia.gov.in/", "The government's seed fund for early startups: check eligibility there"),
        ("https://en.wikipedia.org/wiki/Startup_India", ""),
        ("https://www.youtube.com/watch?v=ipBSZL3t6f4", "Writing a research grant proposal"),
    ],
    "pitching": [
        ("https://www.youtube.com/watch?v=l0hVIH3EnlQ", ""),
        ("https://openlibrary.org/works/OL23621122W", ""),
    ],
    "operations_management": [
        ("https://nptel.ac.in/courses/110105755", ""),
        ("https://www.youtube.com/watch?v=_VJkKZFuRvE", ""),
    ],
    "team_leadership": [
        ("https://nptel.ac.in/courses/110107159", ""),
        ("https://learn.mit.edu/courses/course-v1:MITxT+2.961.2x", ""),
    ],
    "project_management": [
        ("https://nptel.ac.in/courses/110104073", ""),
        ("https://www.youtube.com/watch?v=uWPIsaYpY7U", ""),
    ],
    "startup_legal_compliance": [
        ("https://nptel.ac.in/courses/109105098", ""),
        ("https://www.youtube.com/watch?v=lEqx_nN7g5I", "General information, not legal advice"),
    ],
    "intellectual_property_management": [
        ("https://www.youtube.com/watch?v=1viuhVp8Ugk", ""),
        ("https://openlibrary.org/works/OL2077848W", ""),
    ],
    # MS abroad / PhD
    "research_methodology": [
        ("https://ocw.mit.edu/courses/11-233-crafting-research-questions-and-qualitative-methodology-fall-2005/", "How to frame a research question"),
        ("https://nptel.ac.in/courses/109107741", ""),
    ],
    "research_literature_review": [
        ("https://en.wikipedia.org/wiki/Literature_review", ""),
        ("https://www.youtube.com/watch?v=YdrO3g2flVo", ""),
        ("https://openlibrary.org/works/OL2631702W", ""),
    ],
    "experimental_design": [
        ("https://nptel.ac.in/courses/110105087", ""),
        ("https://ocw.mit.edu/courses/14-310x-data-analysis-for-social-scientists-spring-2023/resources/14310x-lecture-15_mp4/", ""),
        ("https://www.youtube.com/watch?v=ZoaUu6iRE64", ""),
    ],
    "data_analysis": [
        ("https://ocw.mit.edu/courses/14-310x-data-analysis-for-social-scientists-spring-2023/resources/14310x-lecture-1_mp4/", "The first lecture of a full course"),
        ("https://learn.mit.edu/programs/program-v1:MITx+PSDA", ""),
    ],
    "numerical_methods_simulation": [
        ("https://ocw.mit.edu/courses/10-34-numerical-methods-applied-to-chemical-engineering-fall-2015/", "Graduate course, chemical engineering examples"),
        ("https://nptel.ac.in/courses/115103114", ""),
    ],
    "scientific_writing": [
        ("https://www.youtube.com/watch?v=jLPCdDp_LE0", ""),
        ("https://en.wikipedia.org/wiki/Scientific_writing", ""),
    ],
    "research_proposal_writing": [
        ("https://www.youtube.com/watch?v=eALzUfkQJRU", ""),
        ("https://www.youtube.com/watch?v=166FXhGd9T4", ""),
        ("https://en.wikipedia.org/wiki/Research_proposal", ""),
    ],
    "statement_of_purpose_writing": [
        ("https://www.youtube.com/watch?v=fQP1rXzZbbQ", "With a real statement as the example"),
    ],
    "analytical_writing": [
        ("https://www.youtube.com/watch?v=KSL3XXrFfH4", ""),
        ("https://www.youtube.com/watch?v=2q6kA8jdOcw", ""),
        ("https://en.wikipedia.org/wiki/Graduate_Record_Examinations", ""),
    ],
    "english_language_proficiency": [
        ("https://www.youtube.com/watch?v=pTjMMnm-kiQ", "Which test to take"),
        ("https://en.wikipedia.org/wiki/Test_of_English_as_a_Foreign_Language", ""),
        ("https://en.wikipedia.org/wiki/International_English_Language_Testing_System", ""),
    ],
    # MBA / CAT
    "cat_quantitative_ability": [
        ("https://www.youtube.com/watch?v=KxuWgx08XgQ", "Arithmetic, the largest part of QA"),
        ("https://www.youtube.com/watch?v=Ppgo0iWe2jo", "Revision"),
        ("https://en.wikipedia.org/wiki/Common_Admission_Test", ""),
    ],
    "cat_dilr": [
        ("https://www.youtube.com/watch?v=dsWgTjEMyUo", ""),
        ("https://www.youtube.com/watch?v=KmNj_50IspI", ""),
    ],
    "cat_varc": [
        ("https://www.youtube.com/watch?v=4Ns1jYVuJ7s", ""),
        ("https://www.youtube.com/watch?v=Nszlc8zAmwM", "A preparation plan for the section"),
        ("https://openlibrary.org/works/OL34822674W", ""),
    ],
    "business_awareness": [
        ("https://www.youtube.com/watch?v=9LUaSRAchgQ", ""),
    ],
    "written_ability_test": [
        ("https://www.youtube.com/watch?v=OuA9eAoPGok", ""),
        ("https://www.youtube.com/watch?v=glDuJk4kFTc", ""),
    ],
    "gd_pi": [
        ("https://www.youtube.com/watch?v=gXId9M2w5LU", "A recorded mock group discussion"),
        ("https://www.youtube.com/watch?v=8BOhKBaiIM4", ""),
    ],
}

# collected by hand from the bodies' own pages: (for, source_id, name, url, kind, provider, note, licence)
OFFICIAL = [
    ("guide:upsc_cse", "GUIDE-UPSC-CAL-2027", "UPSC programme of examinations 2027 (as on 20.05.2026)", "https://www.upsc.gov.in/uploads/2026/06/Calendar-Year-2027-Engl-200526.pdf", "pdf", "Union Public Service Commission", "The dates on the Goal page come from here", "Government publication, link only"),
    ("guide:upsc_cse", "GUIDE-UPSC-CSM-2026", "Civil Services (Main) Examination 2026: notices and papers", "https://upsc.gov.in/active-examinations/civil-services-main-examination-2026/", "official", "Union Public Service Commission", "The last cycle's notices, timetable and question papers", "Government publication, link only"),
    ("guide:upsc_cse", "GUIDE-UPSC-PAST", "UPSC previous examinations and question papers", "https://upsc.gov.in/previous-exam-details/", "official", "Union Public Service Commission", "", "Government publication, link only"),
    ("guide:upsc_cse", "GUIDE-NCERT", "NCERT textbooks, Classes 6 to 12", "https://ncert.nic.in/textbook.php", "official", "NCERT", "The usual base for history, geography, polity and economy", "Government publication, link only"),
    ("guide:startup", "GUIDE-STARTUP-INDIA", "Startup India", "https://www.startupindia.gov.in/", "official", "Government of India (DPIIT)", "Recognition, schemes and registration steps", "Government publication, link only"),
    ("guide:startup", "GUIDE-MIT-15393", "Nuts and Bolts of New Ventures (MIT OpenCourseWare)", "https://ocw.mit.edu/courses/15-393-nuts-and-bolts-of-new-ventures-january-iap-2025/", "course", "MIT OpenCourseWare", "A short course on starting a venture", "CC BY-NC-SA 4.0"),
    ("guide:higher_studies", "GUIDE-ETS-GRE", "GRE General Test", "https://www.ets.org/gre.html", "official", "ETS", "Test dates, centres and the official preparation material", "Publisher's terms, link only"),
    ("guide:higher_studies", "GUIDE-ETS-TOEFL", "TOEFL iBT", "https://www.ets.org/toefl.html", "official", "ETS", "", "Publisher's terms, link only"),
    ("guide:higher_studies", "GUIDE-IELTS", "IELTS", "https://ielts.org/", "official", "IELTS", "The other English test most universities accept", "Publisher's terms, link only"),
    ("guide:mba_cat", "GUIDE-CAT", "Common Admission Test (CAT)", "https://iimcat.ac.in/", "official", "The IIM running CAT that year", "Registration, dates and the exam pattern, once announced", "Publisher's terms, link only"),
]
# a source row with no link: what the typical windows rest on when no body publishes them
HEURISTIC = ("GUIDE-TEAM-HEURISTIC", "Team heuristic: typical timing of applications and interviews", "From how past cycles ran; not an official date")

LICENCE = {
    "nptel": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "mit": ("CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
    "wikipedia": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "youtube": ("Standard YouTube licence", "https://www.youtube.com/t/terms"),
    "books": ("Book record only", "https://openlibrary.org/help/faq/using"),
}
KIND = {"youtube": "video", "nptel": "course", "mit": "course", "wikipedia": "reference", "books": "book"}


def main(crawl: str) -> None:
    found: dict[str, dict] = {}
    with open(crawl, newline="") as f:
        for r in csv.DictReader(f):
            found.setdefault(r["url"], r)
    official_urls = {o[3]: o for o in OFFICIAL}
    out, src_rows = [], []
    n = 0
    for skill, picks in PICKS.items():
        for rank, (url, note) in enumerate(picks, 1):
            n += 1
            sid = f"GUIDE-{n:03d}"
            if url in found:
                r = found[url]
                source = r["source"]
                name, provider = r["title"].strip(), (r["author"] or source).strip()
                kind = r["kind"] or KIND.get(source, "article")
                lic = LICENCE.get(source, ("Unverified", ""))
            elif url in official_urls or url.startswith(("https://pib.gov.in", "https://prsindia.org", "https://seedfund.startupindia.gov.in", "https://upsc.gov.in")):
                name = {"https://pib.gov.in/": "Press Information Bureau", "https://prsindia.org/": "PRS Legislative Research",
                        "https://seedfund.startupindia.gov.in/": "Startup India Seed Fund Scheme",
                        "https://upsc.gov.in/previous-exam-details/": "UPSC previous examinations and question papers"}[url]
                provider, kind, source = name if "prs" in url else "Government of India" if "upsc" not in url else "Union Public Service Commission", "official", "hand"
                lic = ("Government publication, link only", "") if "prs" not in url else ("Publisher's terms, link only", "")
            else:
                raise SystemExit(f"{skill}: {url} is in neither the crawl nor the hand-collected list")
            out.append({"for": skill, "rank": rank, "name": name, "url": url, "kind": kind, "provider": provider, "source_id": sid, "note": note})
            src_rows.append(_source("Guidance resource", sid, name, url, f"Skill area {skill}; found by {source}", lic))
    for gid, sid, name, url, kind, provider, note, lic in OFFICIAL:
        out.append({"for": gid, "rank": len([o for o in out if o["for"] == gid]) + 1, "name": name, "url": url, "kind": kind, "provider": provider, "source_id": sid, "note": note})
        src_rows.append(_source("Exam milestone" if "CAL" in sid or sid in ("GUIDE-CAT", "GUIDE-ETS-GRE", "GUIDE-ETS-TOEFL", "GUIDE-UPSC-CSM-2026") else "Guidance resource", sid, name, url, f"Collected by hand for {gid}", (lic, "")))
    src_rows.append(_source("Exam milestone", HEURISTIC[0], HEURISTIC[1], "", HEURISTIC[2], ("No applicable licence documented", "")))

    KB.mkdir(parents=True, exist_ok=True)
    with (KB / "resources.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["for", "rank", "name", "url", "kind", "provider", "source_id", "note"])
        w.writeheader()
        w.writerows(out)

    with SOURCES.open(newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        keep = [r for r in reader if r["data_type"] not in ("Guidance resource", "Exam milestone")]
    with SOURCES.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(keep)
        w.writerows({k: row.get(k, "") for k in header} for row in src_rows)
    print(f"{len(out)} links in resources.csv; {len(src_rows)} rows in sources.csv")


def _source(data_type: str, sid: str, title: str, url: str, locator: str, lic: tuple[str, str]) -> dict[str, str]:
    return {
        "data_type": data_type,
        "domain": "Guidance goals",
        "source_id": sid,
        "title": title,
        "source_url": url,
        "source_locator": f"{locator}; as of {FETCHED}",
        "as_of": FETCHED,
        "as_of_basis": "checked",
        "licence": lic[0],
        "licence_url": lic[1],
        "reuse_status": "Link only",
        "notes": "Curated for a guidance-only goal (docs/guidance-goals/README.md). Linked, never copied.",
        "recorded_licence": lic[0],
        "licence_basis": "Licence of the hosting platform" if lic[1] else "No applicable licence documented",
        "publisher_evidence_url": lic[1],
    }


if __name__ == "__main__":
    main(sys.argv[1])
