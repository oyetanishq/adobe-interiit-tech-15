# The SQL case room: the template's detective UI on our SQL story cases

Status: **built** (5 Dec 2026), phases 0–4 in one pass. Sections 1–7 are the plan as written; section 8 records
the decisions taken, and section 9 what was built and where it differs from the plan.

## In short

`template/the-last-semester/index.html` ("The Last Statement") is a one-file noir detective game: an illustrated
intro, a case dossier, and a three-column "office" with a rail of case files on the left, the active chapter in
the middle (under a window whose sky moves from dusk to dawn as chapters close), and case intelligence on the
right (hints, score, suspects, evidence, the database). Around that sit an evidence board with red strings, a
suspect dossier, a records browser, a verdict and a final report. It runs its own SQLite (sql.js) in the browser
and keeps its answers in a sealed blob on the page.

Our SQL cases (docs/assessment/sql-game/sql-story-questions.md) already have the harder half: two investigations of nine chapters
each, every chapter a real `software: sql` practical graded by the grader on a sample and a hidden dataset, a
clue per solved chapter, three hints per chapter, a diagnosis after a miss, and written debriefs. What they lack
is the room. Today a case is a list of cards (`/practice/cases`) and each chapter opens the generic task page.

The plan: **build the template's UI as a React page over our data, and keep our grading.** We port its look
(CSS, fonts, the procedural art) and its screens, drop its engine and sealed answers, and add the content it
needs that our cases don't have yet: people, an evidence board, a verdict.

> The template folder is gitignored (`.gitignore`: `template`). Nothing of it is in git, so the port copies what
> it uses into `apps/web` as our own code. The rest of the folder stays out.

---

## 1. The two sides

| | The template | Ours |
|---|---|---|
| Cases | 1 case, 6 chapters + 1 bonus | 2 cases (`leaderboard_leak`, `placement_leak`), 9 chapters each + debriefs |
| Engine | SQLite (sql.js) in the browser, instant | DuckDB in the grader: **Run** on the sample (doesn't count), **Submit** on sample + hidden (counts) |
| Checking | JS checks in the page; answers in a reversed base64 blob | the `sql.result` rubric in the grader; nothing secret reaches the browser |
| Order | chapters lock until the one before is solved | any order; the board points to the next |
| Tables | released one by one (`UNLOCK_COUNT`) | each chapter names its `tables` |
| Hints | on demand, 3 per chapter, −20 XP each | one more after each miss, free (`stories.hint`) |
| After a miss | trap detection: names the mistake | `stories.diagnose`: rows, repeats, NULLs, columns on the sample |
| Score | XP: 100 a chapter, −20 a hint, −5 a wrong run, floor 20; rank | full marks or not; the first full submit is mastery evidence |
| Story | case note, task, a clue card (title, lines, handwritten note) | `recap_md`, `story_md`, `task_md`, one `clue` string |
| People | a dossier with portraits, facts revealed by chapter, statements | none (names exist only inside the worlds) |
| Board | hand-placed items and strings, revealed by chapter | none |
| Ending | verdict (culprit, chain of evidence, motive, timeline), final report | the last chapter's clue says "Case closed" |

## 2. Screen by screen: what carries over

| Template piece | Source in our data | Work |
|---|---|---|
| **Intro** (scene, case tag, title, paragraphs, pinned mini cards, "Open the case") | `case.yaml` `title`, `intro_md`; mini cards from people's statements | Port. Shown on a case's first visit (remembered in the browser), always reachable from the rail |
| **Briefing dossier** (folder tab, stamp, facts, polaroid, objective, "how it works") | `case.yaml` new `brief` block (facts, objective) | Port; "how it works" rewritten for Run and Submit |
| **Rail** (overview, board, suspects, database, chapters with OPEN / SOLVED / LOCKED, verdict, report, score foot) | `/practice/cases` chapter states | Port; debriefs listed under the chapter they follow; no bonus slot |
| **Chapter pips** (progress dots under the window) | chapter states | Port (9 pips, each labelled with its concept) |
| **Window** (sky from dusk to dawn) | solved count | Port the art; map 0–9 solved onto the 7 sky stages |
| **Case note** (pinned paper) | `story_md` | Port |
| **The task** | `task_md` + "Return exactly these columns" + row-order line | Port |
| **SQL editor** (textarea over a highlighter, Ctrl/⌘+Enter) | `components/code-editor.tsx` (CodeMirror, `lang-sql`) | Reuse ours with a noir theme. Two buttons: **Test on the sample** (Run) and **File it** (Submit) |
| **Result table** | the attempt's sample dataset (`actual`, and `expected` on a miss) | Port the table look; show expected beside actual on a miss as `ResultPanel` does |
| **Feedback** (error, warning, shake, "SQLite says") | the attempt's error; `story_help.diagnosis` | Port; "DuckDB says" |
| **Clue card** ("Evidence" stamp, title, lines, handwritten note, meta) | `clue`, new optional `clue_title` and `clue_note` | Port |
| **Detective's notes** (hints) | `story.hints` | Port; see decision 8.3 |
| **Chapter XP / main-case XP / rank** | attempts (and hint reveals) | Port if decision 8.2 says yes; display only |
| **Persons of interest / suspect dossier** | new `people` in `case.yaml` | Port; portraits from the art module |
| **Evidence discovered** (chips) / **evidence board** (cork, pinned items, red strings, zoom) | solved clues + people + new `board` block | Port; items auto-placed unless the YAML gives `x`, `y` |
| **Police database** (table cards, sealed sets, columns, Peek) | `case.yaml` `tables` (with column meanings, already written) + each chapter's `tables` | Port; Peek reads the sample CSV (section 4) |
| **Verdict** (stamp, culprit polaroid, chain, motive, timeline, your record) | new `verdict` block | Port; served only once the last chapter is solved |
| **Final report** | chapter states, attempts, debriefs | Port the record table and evidence list; the **debriefs are the report's written part** |
| Modal, live region, focus moves, reduced motion, drawer under 860 px | — | Port as they are |

Not ported: the sql.js engine and `sql-asm.js` (1.3 MB), the sealed answer blob, the in-page trap checker, the
"case designer view" (it shows the solution), the bonus chapter, and the evidence JSON copy and download (our
attempts already are the evidence).

## 3. Content to write

Each case gains four blocks in `case.yaml`, and chapters gain optional fields. None of it changes grading.

```yaml
# case.yaml
brief:
  facts: [["Competition", "Monsoon Cup"], ["Dates", "2 to 15 March 2026"], ["Flagged team", "T-117, Gradient Descent"]]
  objective: Find out how T-117 reached first place, using the club's database.
people:                       # the suspect dossier and the board's photographs
  - key: kabir
    name: Kabir Menon
    role: Competitor, team T-117
    after: 5                  # appears once chapter 5 is solved (0 = from the start)
    statement: "I was working on the model all week."
    facts: [[5, "Opened labels_private.csv"], [8, "Opened it 95 s after the leaderboard snapshot"], [9, "Uploaded 30 minutes later, from home"]]
    status: [[0, "Person of interest", ""], [9, "Responsible", "red"]]   # [after, text, tone]
    look: {}                  # optional; otherwise the portrait comes from a hash of the key
board:
  items:                      # documents beside the clues and photos the board adds by itself
    - {id: snapshot, after: 8, kind: doc, head: "ACCESS LOG", title: "F-07 at 23:14", lines: ["…"]}
  links: [[clue5, kabir, 5], [clue8, kabir, 8, red]]      # [from, to, after, style]
verdict:                      # served only when the last chapter is solved
  culprit: kabir
  intro: …
  chain: [{chapter: 5, text: …}, {chapter: 8, text: …}, {chapter: 9, text: …}]
  motive: …
  timeline: [{t: "15 Mar 23:14", e: …}]
```

```yaml
# chapters/NN.yaml, new and optional
clue_title: "The vault was opened"     # the clue card's heading; `clue` stays its body
clue_note: "Ask why a competitor needs the private labels."   # handwritten line
concept_label: "Three-table JOIN"     # else built from `concepts` (where → WHERE, join3 → three-table JOIN, …)
```

Validator additions (`lib/validate.py`): every `after` is 0 to the chapter count; every key a link or the
verdict names exists; a person's name and id appear in the sample world (so the dossier and the data agree);
the verdict's chain cites real chapters; no fact is dated before the chapter that could find it.

Writing the people and the verdict for both cases is the one real authoring job. It follows the planted facts
that `world.py` already documents (Kabir Menon and Riya Desai for the Leaderboard Leak; Varun Pillai and Sahil
Verma for the Placement Leak).

## 4. API

The case-level content rides with the questions so it uses the existing build and re-append flow (no new table,
no new seed step). The build writes it into each chapter's `story` (about 3 KB, repeated nine times):

- `story.case`: `intro_md`, `brief`, `tables` (with meanings), `people`, `board`, `verdict`. **Server only.**
- `story` gains `story_md`, `task_md`, `columns`, `ordered_rows`, `tables`, `concepts`, `concept_label`,
  `clue_title`, `clue_note`. The first six are already in the statement, so they join `STORY_PUBLIC`
  (`bank.py`); the clue fields stay server only, like `clue` and `hints`.

Endpoints:

| Endpoint | What it returns |
|---|---|
| `GET /api/me/practice/cases` | unchanged (the case list) |
| `GET /api/me/practice/cases/{case_id}` (new) | the room's whole state for this student: case meta and brief; chapters with state, concept label, and clue card if solved; tables with open or sealed; people and their facts filtered to the solved chapters; board items and links filtered the same way; the verdict if the case is closed; debriefs with state; per-chapter record (attempts, failed submits, first open, solved at) |
| `GET /api/me/questions/{qid}` | unchanged; the room uses it for the open chapter (grader availability, sample file names) |
| `POST /api/me/questions/{qid}/code` | unchanged; Run and Submit |
| `POST /api/me/practice/cases/{case_id}/hints/{qid}` (phase 3) | reveals the next hint and records it |

Gating lives in `stories.py`, next to the clue logic: a person, fact, board item or link is sent only if its
`after` chapter is solved; the verdict only if every chapter is. Tests assert none of it leaks early.

**Peek** reads the sample CSV of the earliest chapter that uses the table, through the existing
`GET /questions/{qid}/files/{name}`, and shows its first six rows. It is parsed in the browser; no engine.

## 5. Web

A full-window route, like the interview room, lazily loaded so its fonts and art load only there:

```
/practice/cases                      the case list, restyled as case folders (phase 4)
/practice/cases/:caseId              → the room (replaces today's single-case page)
/practice/cases/:caseId/:view        intro | brief | board | suspects | records | verdict | report | ch-N
```

```
apps/web/src/pages/case-room/
  index.tsx        loads the case, holds the view, the screens (intro, brief, work)
  rail.tsx  intel.tsx  chapter.tsx  board.tsx  suspects.tsx  records.tsx  verdict.tsx  report.tsx
  art.ts           the template's Art module: sky stages, skyline, office, portrait(key)
  case-room.css    the template's CSS, scoped under .case-room
apps/web/src/lib/attempt.ts   useAttempt + pollAttempt, moved out of practice/question.tsx so both use one flow
```

- **CSS.** The template's tokens (`--paper`, `--amber`, `--red`, `--teal`, …) and rules move into
  `case-room.css` under `.case-room`, so nothing leaks into the app's `fork-*` styles. The designer-view rules
  are dropped.
- **Fonts.** Self-hosted with `@fontsource` like the app's other fonts (Special Elite, Courier Prime, Caveat,
  IBM Plex Sans, IBM Plex Mono), imported by the room only. No Google Fonts request.
- **Editor.** `code-editor.tsx` gets a theme option; the room passes a paper-on-charcoal theme.
- **Art.** `harbour()`, `office()`, `portrait()` and the stage tables port as functions that return SVG
  strings, rendered with `dangerouslySetInnerHTML` (static, generated by us, no user text inside). The window
  caption reads the case's setting, not "Harbour district".
- **The generic task page stays.** Mastery, topic tasks, checks (`?check=`) and timed sets keep opening
  `/practice/q/:id`; its story strip gains "Open in the case room".

## 6. Phases

**Phase 0: groundwork.** Move `useAttempt` into `lib/attempt.ts`. Add the theme option to the editor. Add the
fonts. Port `case-room.css` and `art.ts` and render a static room with fake data to check the look at 1440 and
375 px.

**Phase 1: the room on today's data.** Build adds the public story fields and `story.case` (intro, tables);
re-append. `GET /practice/cases/{case_id}`. Intro, brief, rail, pips, window, chapter (note, task, editor, Run,
Submit, result, diagnosis, the next automatic hint, clue card, next chapter), records with Peek, evidence chips,
and the evidence list. Done when a student can play the Leaderboard Leak from chapter 1 to 9 in the room, with
the window reaching dawn, and the page works under 860 px and with reduced motion.

**Phase 2: people, board, verdict.** Write `brief`, `people`, `board`, `verdict` and the clue fields for both
cases; the validator checks; gating and its tests; the suspect dossier, persons of interest, the board with
strings and zoom, the verdict screen.

**Phase 3: the game loop.** On-demand detective's notes, the case score and rank (if 8.2 and 8.3 say so), trap
nudges, and the final report with the investigation record and the debriefs. Trap nudges: the build stores
each trap's sample result as a hash (server only); when a student's sample result matches one, `story_help`
adds that trap's `why` ("`>` instead of `>=` drops a team created at exactly midnight"). This is the
template's trap detection, but checked against results rather than guessed from the query text.

**Phase 4: polish.** A campus skyline for the window in place of the harbour; the case list as folders; the
board's string animation; "Open in the case room" on the task page.

Checks for every phase: `npx tsc -b` in `apps/web`; `uv run pytest` for `stories.py` and the endpoint, with
gating tests; a browser check in Playwright against the test database.

## 7. Risks

- **Run is slower than the template's.** A Run goes through the grader queue (seconds, not milliseconds). The
  room shows a typed "Sending it to the records room…" line while it waits. An in-browser DuckDB (WASM) for
  free scratch queries could come later; it would have to be DuckDB, not SQLite, or results would differ from
  the grader's.
- **Out-of-order solves.** A chapter solved from Mastery before the room unlocks it must show as solved, with
  its clue, and must not unlock the people or the verdict of other chapters.
- **Spoilers in the payload.** Everything server-only (clues, hints, people after their chapter, the verdict)
  has a test that it is absent before it is earned.
- **Size.** The template is about 2,450 lines of CSS and 1,800 of script. Most of the CSS ports as is; the
  script is rewritten as components.

## 8. Decisions (taken: each as recommended, except 5, where the campus was drawn straight away)

1. **Full window or inside the app shell?** Recommended: full window, like the interview room. The three
   columns need the width, and the room is meant to feel like a different place.
2. **Score and rank?** Recommended: yes, for display only. 100 a chapter, −20 a revealed hint, −5 a failed
   Submit (Runs free), floor 20; ranks by total. It never feeds mastery, which keeps using the first full
   submit.
3. **Hints on demand or after each miss?** Recommended: on demand, as in the template (a "Reveal note" button,
   one at a time, stored per student). The diagnosis after a miss stays free and automatic.
4. **Lock chapters in order?** Recommended: yes in the room (the story reads in order and tables are released
   with it), with solved chapters always open. The generic task page stays unlocked, so Mastery and checks are
   not affected.
5. **The window: harbour or campus?** Recommended: port the harbour in phase 1 with a neutral caption, and
   draw a campus skyline in phase 4. Both cases happen on campus.

## 9. As built

**Where it differs from the plan**

- **Hints have their own endpoint, shared with the task page:** `POST /api/me/questions/{qid}/hint`, not under
  the case. Revealed steps go in `story_hints` (migration `0046_story_hints.py`: user, question, step, `at` on the
  engine clock like `attempts.at`). The task page lost its automatic hint after a miss; both screens read the
  same count, so there is no free way round the cost. After a chapter is solved, notes are free.
- **Score** (`api/stories.py`, display only): `record()` per chapter from the attempt history (solved = any graded
  submit at full marks, ever; misses = graded submits before that; hints paid = revealed at or before the solve);
  `score()` = 100 − 20 per paid hint − 5 per miss, floor 20. Rank by share of the best still possible: 86.5% and
  over Lead investigator, 63% Investigator, else Analyst; shown only once the case is closed (`best_rank` before).
- **Trap nudges:** `fingerprint(columns, rows)` = sha256 of the lowercased columns and the sorted rows (cells as
  the executor gives them), cut to 24 characters, stored on each trap by the build. Only results of 50 rows or
  fewer get one, because the grader's visual carries at most 50. `stories.py e2e` adds a "trap prints" check:
  the executor's own result for each trap must give the stored print.
- **Case content checks:** `validate.case_errors` (people, board bounds and kinds, links, stamp tones, the
  verdict's chain, no HTML, every person's id and name present in the sample data), run by `stories.py check`.
- **Files** (fewer than planned; the views share one file):

  ```
  apps/web/src/pages/case-room/
    index.tsx     route, loading, the intro, the work screen: rail, pips, window, intel panel
    chapter.tsx   a case file: note, task, editor, Test / File it, result, feedback, clue card, debriefs
    views.tsx     dossier, evidence board, suspects, records (Peek), verdict, final report
    ui.tsx        Rich (case text with **bold**), Portrait, Modal, ResultTable
    util.ts  icons.tsx  art.ts (campus skyline in six sky stages, the office, portraits)
  apps/web/src/styles/case-room.css   the template's 2,200 lines scoped under .case-room, plus a reset and additions
  apps/web/src/lib/attempt.ts         useGraderAttempt + pollAttempt, used by the room and the task page
  ```
- **The address always names a view.** A bare `/practice/cases/:caseId` (or a locked file's address) is replaced
  with the open file's, so solving a file never moves the student on before they have read its clue. Without
  that, the room jumped to the next file the moment the clue arrived (found in the browser check).
- **The list** (`/practice/cases`) stays inside the app shell, as manila folders with the case number, its line,
  the nine files as squares and one button into the room.

**Content.** Both cases now carry `setting`, `brief`, `people`, `board` and `verdict` in `case.yaml`, and a
`clue_title` and `clue_note` per chapter. Leaderboard Leak: 5 people, 17 board items, 18 strings, culprit Kabir.
Placement Leak: 5 people, 17 items, 19 strings, culprit Varun. Facts on the board were checked against both the
sample and the hidden data; where the two differ (counts, exact times) the text avoids the number.

**Checked**

- API: the whole suite on the throwaway database (756 passed, 1 skipped), plus a new test that goes through the
  room and hint endpoints (gating, one hint at a time, never past the last, 404s).
- Data: `stories.py check`, `build` and `e2e` all pass for the 18 chapters (references full marks, traps
  caught, alternates full marks, trap prints equal).
- Web: `npx tsc -b`, eslint on the new files, `pnpm run build` (the room is its own chunk: 69 kB JS, 42 kB CSS
  with the fonts).
- Browser (Playwright, test database, the dev grader): the list; intro, dossier, file 1 with a trap run (named
  as the known slip), a filed reference, the clue, a note costing 20, the board and a modal, suspects, Peek,
  the report, a locked file's address, and the phone layout. Then the whole Placement Leak played through the
  room's own buttons to the verdict: people appear at files 5 and 6, the window goes from dusk to dawn, 900/900
  and Lead investigator, 17 items and 19 strings on the board, no console errors.

**To run it:** after the usual rebuild and re-append (sql-story-questions.md), restart the API: it applies
migration 0046 and syncs the seed at startup. A running `make dev` API does **not** notice a re-append on its own
(`--reload` watches `apps/api/src` only), so it keeps serving the old rows, and the room shows "…" for the case
note and the task, "#—" for the case and 0/0 records. Restart it, or `touch apps/api/src/api/questions.py`. The grader needs no restart for this change (only the `story` block
changed, not the grading files), though `make grader` does no harm.

**Open: content the agents found and left alone** (the grading is right; these are story texts)

- Placement Leak: some clue and recap times are true only on the sample (ch5 clue and ch6 recap "08:12",
  hidden 08:05:41; ch7–9 recaps "09:58", hidden 09:51:02; ch9 clue "three minutes past ten", hidden 10:11).
  Sahil's offer isn't the first Zentro offer on results day in the hidden data. Nothing in the data backs the
  09:30 screenshot, so the motive says "likely". Two planted facts are never revealed by a chapter (Varun
  re-opened the file at 14:02; every interview Sahil had was on Varun's panels).
- Leaderboard Leak: the ch3 clue says gradient boosting "dominates", but the six model types are about even
  (boosting about 32%). Ch1 says "a handful of other late teams" (10 in the sample, 13 hidden). Riya's 15 March
  upload has as big a public/private gap as Kabir's, though she never opened the labels, and no chapter
  explains it (the board states it neutrally, after the verdict).
