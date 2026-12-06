# Docs

Design notes, plans and reports for Kibo (Learning Buddy). Each feature doc is written as a plan; the ones marked
**built** end with a section on what was built and where it differs from the plan. Code comments cite these files
by path (for example `docs/assessment/mastery-checks.md, 2.1`), so keep a file's path when you edit it.

```text
docs/
├── architecture/      how the whole system fits together
├── knowledge-base/    the knowledge base schema (HTML with Mermaid, printed to data/schema.pdf)
├── roadmap/           goals, domains, tracks and how the plan is scheduled
├── guidance-goals/    goals we guide but don't track: UPSC, startup, MS / PhD, MBA
├── assessment/        questions, checks, practice and the AI interviewer
├── sim-practicals/    the first DWSIM, FreeCAD and OpenFOAM practicals
├── community/         Study Circles, video calls and the proactive buddy
├── memory/            how the buddy's long-term memory is kept, read and written
├── mcp/               Kibo as an MCP server for the student's own assistant
├── data-control/      admin edits to profiles, scores and courses, and the re-processing they trigger
├── achievements/      streak rewards, the EXP shop and skill trophies: how they unlock, a showcase, the port plan
├── personalisation/   the mastery model, trade-offs, and the strategy report
├── research-report/   the research report and build blueprint (LaTeX)
├── survey/           the student survey summary (LaTeX, built to data/survey_summary.pdf)
├── stress-testing/    the plan for load, race and outage tests (k6 + Python, code in apps/stress)
└── reference/         inputs from outside: the problem statement, a handoff sheet, a paper
```

## architecture/

| File | What it is |
| --- | --- |
| [architecture-diagrams.md](architecture/architecture-diagrams.md) | Thirteen Mermaid diagrams: system, data flow, topic states, skill check, roadmap build, chat proposals, proactive loop, journey. The single source for the diagrams in `how-it-works.html` |
| [how-it-works.html](architecture/how-it-works.html) | The illustrated explainer page. Refresh its diagrams with `python3 docs/architecture/build_how_it_works.py` |
| [build_how_it_works.py](architecture/build_how_it_works.py) | Copies the diagrams from the Markdown into the page |
| [user-journey.html](architecture/user-journey.html) | A student's journey, every branch |
| [plan.md](architecture/plan.md) | The first prototype plan: onboarding → gap assessment → roadmap → practice → mastery → chat |

## knowledge-base/

| File | What it is |
| --- | --- |
| [schema.html](knowledge-base/schema.html) | The knowledge base schema: every file and field under `data/knowledge_base/`, with Mermaid diagrams; how prerequisites, eligibility and skill coverage are worked out; the required fields and each file's status |
| [schema-tex/](knowledge-base/schema-tex/) | The same schema in LaTeX, styled like the end-term report; `./build.sh` writes `data/schema.pdf` |

## survey/

| File | What it is |
| --- | --- |
| [main.tex](survey/main.tex) | The student academic and career survey summary (637 responses), typeset like the data quality report with its charts drawn in TikZ; `./build.sh` writes `data/survey_summary.pdf` |

## roadmap/

| File | What it is |
| --- | --- |
| [domain-roadmaps.md](roadmap/domain-roadmaps.md) | Pick a domain, start with the basics, add or remove tracks later |
| [career-goals.md](roadmap/career-goals.md) | Career goals on top of domains, with tracks as add-ons |
| [shared-skills.md](roadmap/shared-skills.md) | One SQL, one Python, one statistics across all domains (the shared `core/` domain) |
| [semester-and-roadmap.md](roadmap/semester-and-roadmap.md) | College courses and the roadmap: study each thing once |
| [exam-pause.md](roadmap/exam-pause.md) | No roadmap tasks around exams |
| [restart-and-postponed.md](roadmap/restart-and-postponed.md) | A lighter restart after a silent week; postponed topics come back first |
| [one-clock.md](roadmap/one-clock.md) | The app runs on the real date |

## guidance-goals/

| File | What it is |
| --- | --- |
| [README.md](guidance-goals/README.md) | **Built.** UPSC, startup, MS abroad / PhD and MBA / CAT as guidance-only goals, with what the buddy can and cannot verify |

## sim-practicals/

| File | What it is |
| --- | --- |
| [README.md](sim-practicals/README.md) | The first DWSIM, FreeCAD and OpenFOAM practicals, 6 each: what they check and how they were built (`questions-generator/part-d/`) |

## assessment/

| File | What it is |
| --- | --- |
| [question-bank.md](assessment/question-bank.md) | The question bank: one JSON seed, loaded into Postgres, read by the api and the grader |
| [mastery-checks.md](assessment/mastery-checks.md) | Checks: the ladder of rungs that replaced the quiz, and how answers become evidence |
| [mastery-criteria.pdf](assessment/mastery-criteria.pdf) | The mastery criteria, as a printable sheet |
| [practice-library.md](assessment/practice-library.md) | Practice: every question in the bank, with search and filters |
| [ai-interviewer.md](assessment/ai-interviewer.md) | Interview Studio: modes, plan, marking and what was built |
| [ai-interviewer-explained.md](assessment/ai-interviewer-explained.md) | The same, picture first, for an engineer new to it |
| [sql-game/](assessment/sql-game/) | SQL story cases (`sql-story-questions.md`) and the detective case room UI (`sql-case-room.md`) |

## community/

| File | What it is |
| --- | --- |
| [study-circles.md](community/study-circles.md) | Study Circles: small groups from the same college who help each other |
| [circle-video-calls.md](community/circle-video-calls.md) | Study Together: group video calls on our own LiveKit server |
| [proactive-buddy.md](community/proactive-buddy.md) | The buddy speaks first, through the bell |

## memory/

| File | What it is |
| --- | --- |
| [README.md](memory/README.md) | **Built.** The buddy's long-term memory: the `memory` tables, how a chat turn reads it, how consolidation writes it, `remember_this` / `forget_this`, the student's edits and consent, the note lifecycle, and its limits. Mermaid diagrams |

## mcp/

| File | What it is |
| --- | --- |
| [README.md](mcp/README.md) | **Built.** Kibo as an MCP server. Read tools and preview-only proposals for the student's own assistant, with no outbound calls |

## data-control/

| File | What it is |
| --- | --- |
| [README.md](data-control/README.md) | **Built.** The guidelines' data control: admin view and edit of student profiles, scores and course data, an outbox filled by database triggers (so Adminer edits count too), the reprocessor, and how the buddy picks up each edit. Mermaid diagrams |

## achievements/

| File | What it is |
| --- | --- |
| [README.md](achievements/README.md) | **Built.** The achievements from the `Madhavan` branch (streak milestones, EXP, the shop, buddy cosmetics, skill trophies): how each is unlocked and used, what has to change for `main` (server-side wallet, shields in the streak, trophies from the Mastery view), in phases |
| [showcase.html](achievements/showcase.html) | A sample student's collection: unlocked, locked and equipped, with a streak slider. Art in `art/` |

## personalisation/

| File | What it is |
| --- | --- |
| [README.md](personalisation/README.md) | Personalisation, adaptation and mastery: what we found, what we built, what is left |
| [simple-guide.md](personalisation/simple-guide.md) | The same in plainer words, with a glossary |
| [rules_sim.py](personalisation/rules_sim.py) | Simulates the mastery rules (`python3 docs/personalisation/rules_sim.py`) |
| [tradeoffs_and_adaptation.md](personalisation/tradeoffs_and_adaptation.md) | How the plan balances learning, time, academic load and complexity, with scenarios run on the real engine |
| [tradeoff-scripts/](personalisation/tradeoff-scripts/) | The scripts and outputs behind that document's scenarios and metrics |
| [Personalised_Learning_Journey.html](personalisation/Personalised_Learning_Journey.html) | The journey design the rules come from |
| [strategy-report/](personalisation/strategy-report/) | The personalisation strategy report (LaTeX, `./build.sh`) |
| `personalisation-strategy.pdf`, `personalisation-philosophy.docx` | An earlier export of the strategy and the philosophy note |

## stress-testing/

| File | What it is |
| --- | --- |
| [README.md](stress-testing/README.md) | The plan: k6 load tests, race checks, engine timing and model-outage tests on a throwaway stack with a fake model, and the numbers they give Section XX of the end-term report |

## research-report/

The research report and build blueprint: the PDF, the 214-requirement checklist, research notes and small working
prototypes. See [research-report/README.md](research-report/README.md).

## reference/

| File | What it is |
| --- | --- |
| `problem-statement.pdf` | The problem statement |
| `FORK_P0_Engineering_Handoff.xlsx` | The engineering handoff sheet for the FORK redesign |
| `endterm-submission-guidelines.pdf` | The end-term submission guidelines |
| `kurdi-2020-automatic-question-generation-review.pdf` | Kurdi et al., *A Systematic Review of Automatic Question Generation for Educational Purposes*, IJAIED 2020 |
