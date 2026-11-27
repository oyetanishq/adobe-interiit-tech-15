# Learning Buddy: research report and build blueprint

| Path | What it is |
|---|---|
| `learning-buddy-report.pdf` | The report. Start with section 1 (every question answered in one line) and section 2 (what the judges test). |
| `requirements-checklist.md` | All 214 atomic requirements from the problem statement and the doubt-session answers, with the likely judge test for each. Use it as the tracking sheet. |
| `research-notes/` | Full notes for the 19 research tracks (reasoning, equations, tables, every source link). The report cites only what survived independent fact-checking; the notes hold the rest, with unverified items marked. |
| `reference/` | Small working prototypes from the research: the mastery model with tests, the adaptive diagnostic with its simulation, the code-runner core, the persona covering design, SQLite probes. See `reference/README.md`. |
| `main.tex`, `preamble.tex`, `sections/`, `figures/`, `refs.bib` | LaTeX sources. Diagrams are TikZ, so they can be edited as text. |
| `build.sh` | Builds the PDF. |

## Building the PDF

```sh
./build.sh        # XeLaTeX -> BibTeX -> XeLaTeX x2; output: learning-buddy-report.pdf
```

Requirements: a TeX distribution with XeLaTeX, TikZ, booktabs, longtable, tabularx, enumitem, titlesec,
fancyhdr, natbib, listings, fontawesome5 and hyperref (BasicTeX with those packages is enough). The preamble
uses the macOS fonts Charter, Avenir Next and Menlo when present and falls back to Latin Modern otherwise.

## How the research was done

Nineteen tracks were researched in parallel from primary sources. For each track, two independent reviewers
then re-opened the sources and tried to refute every citation, licence statement and load-bearing claim;
corrections were applied before anything entered the report. A six-viewpoint ideation round produced the ideas
in section 13, and five reviewers red-teamed the finished report against the problem statement, for internal
consistency, technical soundness, use of evidence and readability.

Things to keep in mind when reusing the material:

- Numbers labelled "measured for this report" come from small prototypes on synthetic data. Repeat them on
  the real system and the persona suite.
- All thresholds and weights are starting values. They live in one configuration file by design.
- Several of the most relevant papers are 2026 preprints. Lead with the peer-reviewed ones.
- Licences change. Re-check each source's licence page on the day you bundle it.
