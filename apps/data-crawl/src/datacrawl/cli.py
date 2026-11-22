from __future__ import annotations

import argparse
import sys
from pathlib import Path

CATALOGUE_SOURCES = ("nptel", "ocw", "ossu", "web")
CATALOGUE_DEFAULT_SOURCES = ("nptel", "ocw", "ossu")   # web is opt-in: it finds aggregators (report §4.9 item 4)


def main(argv: list[str] | None = None) -> int:
    """`datacrawl [links] ...` curates links per skill (no model). `datacrawl catalogue ...` is the older model-driven pipeline."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "catalogue":
        return catalogue_main(argv[1:])
    if argv and argv[0] == "links":
        argv = argv[1:]
    return links_main(argv)


def _list(values: list[str] | None) -> list[str]:
    return [x.strip() for v in (values or []) for x in v.split(",") if x.strip()]


def links_main(argv: list[str]) -> int:
    from .links import DEFAULT_PER_SKILL, SOURCES, LinkCrawler, select

    p = argparse.ArgumentParser(prog="datacrawl", description="Collect up to N unique links for every unique skill in new-goals.json. No model calls, no scoring.")
    p.add_argument("--goals", type=Path, default=Path("taxonomy/new-goals.json"), help="goals -> variants -> skills file (default: taxonomy/new-goals.json)")
    p.add_argument("--skills-file", type=Path, default=Path("taxonomy/new-skills.csv"), help="skill_id, name, crawl (default: taxonomy/new-skills.csv)")
    p.add_argument("--goal", action="append", help="only skills used by this goal_id; repeat or comma-separate")
    p.add_argument("--variant", action="append", help="only skills used by this variant_id; repeat or comma-separate")
    p.add_argument("--skill", action="append", help="only this skill_id; repeat or comma-separate")
    p.add_argument("--per-skill", type=int, default=DEFAULT_PER_SKILL, help=f"unique links to keep per skill (default {DEFAULT_PER_SKILL})")
    p.add_argument("--sources", default=",".join(SOURCES), help=f"comma list from {','.join(SOURCES)} (default: all)")
    p.add_argument("--web-queries", type=int, default=3, help="web searches always made per skill; more are made only while a skill is short (default 3)")
    p.add_argument("--delay", type=float, default=3.0, help="seconds between web searches (default 3)")
    p.add_argument("--out", type=Path, default=Path("out"), help="output folder; writes <out>/links/ (default: out/)")
    p.add_argument("--refresh", action="store_true", help="ignore the on-disk cache and ask every source again")
    a = p.parse_args(argv)

    sources = tuple(_list([a.sources]))
    bad = set(sources) - set(SOURCES)
    if bad:
        p.error(f"unknown sources: {sorted(bad)}")
    if a.per_skill < 1:
        p.error("--per-skill must be at least 1")
    if not a.goals.exists():
        p.error(f"file not found: {a.goals}")

    crawler = LinkCrawler(a.goals, a.skills_file, a.out, per_skill=a.per_skill, sources=sources, web_queries=a.web_queries,
                          delay=a.delay, refresh=a.refresh)
    skill_ids = select(crawler.order, crawler.info, _list(a.goal), _list(a.variant), _list(a.skill))
    r = crawler.run(skill_ids)

    print(f"\nwrote {r['links_path']} and {r['skills_path']}")
    print(f"  this run: {r['crawled']} skills, {r['links_this_run']} links   on disk: {r['skills_on_disk']} skills, {r['links_on_disk']} links")
    if r["short"]:
        print(f"  {len(r['short'])} skills have fewer than {a.per_skill} links: {', '.join(r['short'][:8])}{' ...' if len(r['short']) > 8 else ''}")
    if r["with_failures"]:
        print(f"  {len(r['with_failures'])} skills had a source fail (see the note column); run again to retry them")
    if r["web_stopped"]:
        print("  web search was refused repeatedly and was switched off part-way; run again later to fill in the web links")
    return 0


def catalogue_main(argv: list[str]) -> int:
    from .pipeline import Pipeline

    p = argparse.ArgumentParser(prog="datacrawl catalogue", description="Crawl open learning resources into the learning-buddy seed-file layout (catalogue/ + provenance/).")
    p.add_argument("--taxonomy", type=Path, default=Path("taxonomy"), help="folder with skills.csv, topics.csv, goals.json, licences.csv (default: taxonomy/)")
    p.add_argument("--goal", help="goal_id from goals.json to focus discovery on its skills (default: every skill in the taxonomy)")
    p.add_argument("--out", type=Path, default=Path("out"), help="output folder; files are merged into existing ones (default: out/)")
    p.add_argument("--sources", default=",".join(CATALOGUE_DEFAULT_SOURCES), help=f"comma list from {','.join(CATALOGUE_SOURCES)} (default {','.join(CATALOGUE_DEFAULT_SOURCES)})")
    p.add_argument("--per-skill", type=int, default=3, help="max resources per skill per source (default 3)")
    p.add_argument("--no-llm", action="store_true", help="keyword heuristics only; no descriptors, topic tags by name match")
    p.add_argument("--refresh", action="store_true", help="ignore the on-disk HTTP/LLM cache")
    p.add_argument("--strict", action="store_true", help="exit 1 if any validation check fails (unknown licence, bad hours, orphan edges...)")
    a = p.parse_args(argv)

    sources = {s.strip() for s in a.sources.split(",") if s.strip()}
    bad = sources - set(CATALOGUE_SOURCES)
    if bad:
        p.error(f"unknown sources: {sorted(bad)}")

    pipe = Pipeline(a.taxonomy, a.goal, a.out, sources, a.per_skill, use_llm=not a.no_llm, refresh=a.refresh, strict=a.strict)
    r = pipe.run()
    t, d, c = r["this_run"], r["on_disk"], r["checks"]
    print(f"\nwrote {a.out}/catalogue/{{resources,modules,module_topics,licences}}.csv, {a.out}/provenance/sources.csv, {a.out}/crawl-report.json")
    print(f"  this run: {t['resources']} resources, {t['modules']} modules, {t['topic_edges']} topic edges, {t['llm_calls']} llm calls ({t['llm_cache_hits']} cached)")
    print(f"  on disk : {d['resources']} resources, {d['modules']} modules, {d['topic_edges']} topic edges   by usage: {r['by_usage_mode']}")
    if r["skills_in_scope_without_topic_edges"]:
        print(f"  skills with no topic edge yet: {', '.join(r['skills_in_scope_without_topic_edges'])}")
    for k, v in c.items():
        if k == "strict_failures":
            continue
        n = v if isinstance(v, int) else len(v)
        if n:
            print(f"  check {k}: {n}" + (f"  e.g. {v[:3]}" if isinstance(v, list) else ""))
    if r["warnings"]:
        print(f"  {len(r['warnings'])} tagging warnings (dropped invented ids / unverifiable spans), see crawl-report.json")
    if a.strict and c["strict_failures"]:
        print(f"STRICT: failing checks {c['strict_failures']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
