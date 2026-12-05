"""Where to learn a module (strategy B14, docs/roadmap/domain-roadmaps.md): every resource, the student's formats first.

Nothing is hidden. The order is: formats the student picked first, then formats they said to avoid last, then
resources from the student's own domain (a shared topic pools several domains' resources, docs/roadmap/shared-skills.md),
then the module's main resource, the link's confidence, a link over no link, and shorter first.
"""

from __future__ import annotations

from typing import Any

from api.engine import kb

# the format ids of onboarding's choices (web/src/lib/calm-catalog.ts, every goal's list) -> the resource
# formats they ask for (scripts/skill_graph_to_seed.py FORMATS)
PICKS: dict[str, tuple[str, ...]] = {
    "vid": ("video", "course"), "cvid": ("video", "youtube"), "lec": ("video", "course"), "dashw": ("video", "youtube"),
    "cert": ("course",), "yt": ("youtube",), "vis": ("youtube", "video"), "live": ("youtube", "video"),
    "doc": ("reading",), "txt": ("reading",), "blog": ("reading",), "papers": ("reading",), "cheat": ("reading",),
    "wu": ("reading",), "tut": ("reading",), "deriv": ("reading",),
    "chal": ("problems",), "num": ("problems",), "cp": ("problems",), "ctf": ("problems",), "sqlex": ("problems",), "sqlp": ("problems",),
    "gh": ("code",), "nb": ("code",), "impl": ("code",), "real": ("code",),
    "ide": ("interactive",), "viz": ("interactive",), "sim": ("interactive",), "isql": ("interactive",), "labs": ("interactive",), "home": ("interactive",),
    "proj": ("project",), "mlp": ("project",), "app": ("project",), "des": ("project",), "case": ("project",), "dbg": ("project",),
}
# what the student can pick to avoid (onboarding preferences.tsx AVOID) -> the resources it describes
AVOID: dict[str, Any] = {
    "Long videos": lambda r: r.format in ("video", "youtube", "course") and (r.minutes or 0) > 60,
    "Dense textbooks": lambda r: r.format == "reading" and "book" in r.kind.lower(),
}
LABELS = {"video": "Video lectures", "youtube": "Short videos", "course": "Course", "reading": "Reading", "problems": "Problems",
          "code": "Code and notebooks", "interactive": "Interactive", "project": "Project"}
CONFIDENCE = {"high": 0, "medium": 1, "low": 2}


def wanted(learning_formats: list[str] | None) -> list[str]:
    """The resource formats the student's picks ask for, most wanted first (the order they picked them in)."""
    out: list[str] = []
    for pick in learning_formats or []:
        # onboarding stores "<list>_<id>" (calm-catalog preferenceOptions: "all_vid", "sde_yt"); the id is what counts
        for f in PICKS.get(pick.split("_", 1)[-1], ()):
            if f not in out:
                out.append(f)
    return out


def domain_of(settings: dict[str, Any]) -> str | None:
    """The student's domain, from their goal id ("sde:foundations+backend" -> "sde"), or None."""
    goal = settings.get("goal_variant_id") or ""
    return goal.split(":", 1)[0] if ":" in goal else None


def for_module(module_id: str, learning_formats: list[str] | None = None, avoid: list[str] | None = None, domain: str | None = None) -> list[dict[str, Any]]:
    want = wanted(learning_formats)
    rules = [AVOID[a] for a in avoid or [] if a in AVOID]
    rows = kb().resources.get(module_id, [])

    def key(r) -> tuple:
        return (
            want.index(r.format) if r.format in want else len(want),
            any(rule(r) for rule in rules),
            bool(domain) and r.from_domain != domain,
            not r.primary,
            CONFIDENCE.get(r.confidence, 3),
            not r.url,
            r.minutes if r.minutes is not None else 10**6,
            r.name,
            r.section,
        )

    return [
        {
            "name": r.name,
            "section": _shown_section(r.section),
            "url": r.url or None,
            "kind": r.kind,
            "format": r.format,
            "format_label": LABELS.get(r.format, r.format),
            "minutes": r.minutes,
            "difficulty": r.difficulty or None,
            "main": r.primary,
            "from_domain": r.from_domain or None,
            "preferred": r.format in want,
        }
        for r in sorted(rows, key=key)
    ]


def formats(domain_modules: list[str] | None = None) -> list[dict[str, Any]]:
    """The resource formats there are (in a domain), with how many resources each: for the 'prefer this' control."""
    counts: dict[str, int] = {}
    for mid, rows in kb().resources.items():
        if domain_modules is not None and mid not in domain_modules:
            continue
        for r in rows:
            counts[r.format] = counts.get(r.format, 0) + 1
    return [{"format": f, "label": LABELS.get(f, f), "resources": n} for f, n in sorted(counts.items(), key=lambda x: -x[1])]


def _shown_section(section: str) -> str:
    """The part of the resource to open. A note the data's authors left there ("(restructure pending: …)",
    "Whole resource (not scraped …)") is not for students: it shows as no section, meaning the whole resource."""
    low = section.lower()
    if section.startswith("(") or low.startswith("whole resource") or "pending" in low or "scraped" in low:
        return ""
    return section
