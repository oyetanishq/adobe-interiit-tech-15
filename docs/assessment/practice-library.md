# Practice: every question in the bank, with search and filters

Status: **built** (5 Dec 2026), phases 1–3 of section 6, with the recommended answer to each decision in section 7.
Section 9 says where it lives and where it differs from the plan; the sections before it are the plan as written.

## In short

A new **Practice** page in the sidebar's "Your space" (`/practice`) lists every question we have: 4,132 items
across 151 topics. The student searches by name, filters by kind, level, skill, topic, language and their own
progress, and opens any item from the list.

```
 Your space            Practice
 ⌂ Dashboard           [ Search questions, topics, skills          ]        ( My goal | All topics )
 ⌁ My Journey          Kind  [Hands-on 214] [Written 96] [Quiz 640]    Level [1] [2] [3]
 ✳ My Buddy            Mine  [Not tried] [Tried] [Passed]     Skill ▾  Topic ▾  Language ▾  Sort ▾
 ◈ Mastery
 ✎ Practice   ◀ new    950 questions in 41 topics                                        Clear filters
 ▱ Playground          ── Joins · SQL · In progress ───────────────── 12 quiz, 8 new   [Take a check]
                         ○ L2  Hands-on · SQL · The Placement Leak, file 4   Not tried       [Open ↗]
                         ✓ L1  Written                                        Passed, 75%     [Open ↗]
                         ✗ L2  Quiz · Left join keeps unmatched rows          Answered, wrong [Review]
                         ·  L3  Quiz · Anti-join with NOT EXISTS              Comes up in a check
                       ── Window functions · SQL · Locked ──────────────────────────────────────────
                         …                                                                [Show more]
```

Hands-on and written tasks open straight away, as they already do from a topic's task list. **Quiz questions
(MCQs) are listed but not opened one by one until the student has answered them in a check.** After that they
can be reviewed (their answer, the right one, the explanation) and answered again as practice. Section 2 says why.

Nothing about which answers count changes: the page is a new way in to the same question pages, with the same
rules (`api/answers.py`).

---

## 1. What there is to list

From `data/knowledge_base/questions/*.jsonl` (5 Dec 2026):

| | Items | Notes |
|---|---|---|
| Quiz (MCQ) | 2,720 | `software: mcq`. The answer and explanation stay on the server |
| Written | 679 | `software: manual`. Marked by the model against the marking guide |
| Hands-on | 733 | 512 coding tasks (C++ and/or Python; 307 of them CSES problems in SDE's DSA topics), 203 notebooks, 18 SQL story chapters |
| **All** | **4,132** | Levels: 1,146 at level 1, 1,459 at level 2, 1,527 at level 3 |

By domain: AI-ML 2,790, SDE 623, CBF 312, Chemical 312, shared core topics 95 (docs/roadmap/shared-skills.md).

Use `level` (1–3) for the level filter. The free-text `difficulty` field is empty on 3,399 items.

**What the student has today.** There is no list of questions. Since the FORK redesign (29 Nov, `61437b4`)
removed the old topic list, practice is reached only through a topic: My Journey, Mastery's skill atlas and the
dashboard link to a topic's check (`/practice/quiz/<topic>`) or its task list (`/practice/tasks/<topic>`), and
the SQL cases have their own list (`/practice/cases`). `/practice` itself redirects to `/journey`.

## 2. The one rule that shapes the page: a check needs questions the student hasn't seen

Only a first answer counts as evidence, and checks pick **items the student has never seen**
(docs/assessment/mastery-checks.md §2.1, §2.3). That is why MCQs are served only inside a check today, never one by one:
`GET /api/me/questions/{id}` refuses an MCQ.

If the library let a student open any MCQ:

- **They could read it and leave.** Nothing records a question that was read but not answered. When a check later
  asks that question, the student has already looked up the answer, and it still counts as a first answer.
- **If opening one counted as having seen it, browsing would use up the checks.** Outside AI-ML a topic has about
  12 MCQs in all. A student who browses a topic's questions leaves its module checks and re-checks with nothing new
  to ask, so rung 1 is skipped and the topic can't be checked.
- **Picking their own questions skews the evidence.** A student who answers only the questions they know gets a
  mastery the checks would not give.

So the page works like this:

| Item | Not answered yet | Answered (or seen as a worked example) |
|---|---|---|
| **Quiz** | Listed: title, topic, level. No statement and no button: "Comes up in a check". The topic's header has **Take a check** | **Review**: the question, their answer(s), the right option, the explanation. **Answer again** as practice |
| **Written** | **Open**: the existing question page. The first answer counts, as today | **Open**: same page, earlier marks shown. Later answers are practice |
| **Hands-on** | **Open**: the existing question page. The first full submit counts | **Open**: retries count a day apart, up to 3 (§2.1), as today |

Written and hands-on items gain no new risk: any topic's task list already offers them all
(`/practice/tasks/<topic>`). The read-and-leave gap exists for them today too; section 7, decision 3 asks whether
to close it.

Reviewing an MCQ the student has answered is new. Today the explanation shows only for a moment, inside the check.
"Answer again" saves the attempt as practice, so it never counts. It is a repeat (`WHY["repeat"]`), and the
question was already out of the unseen pool, so no check loses anything.

## 3. The page

**Route and sidebar.** `/practice` replaces its redirect. The sidebar's "Your space" gets
`{ to: "/practice", label: "Practice", icon: "✎" }` after Mastery. `NavLink` without `end` keeps it highlighted on
`/practice/q/…`, `/practice/tasks/…` and `/practice/cases`. The phone strip picks it up from the same list. It is
for students only (inside `RequireAuth role="student"`), in the FORK look (`fork-page`, `card`, `pill`,
`listline`, as `pages/practice/tasks.tsx`).

**Search.** One box. It matches the item's title, its topic, its skill and its SQL case. Every word must match,
and case is ignored. Enter is not needed (debounced, 250 ms), and `/` focuses the box. Statement text is not
searched: an MCQ's statement includes its options, and search shouldn't be a way to probe questions the student
hasn't been asked (section 7, decision 4).

**Filters.** Each is a set of chips or a menu with a count beside every choice. Counts use every other filter,
so they show what picking a choice would give:

| Filter | Choices | Default |
|---|---|---|
| Scope | My goal (the goal's topics, as `required_levels`) · All topics | My goal |
| Kind | Hands-on · Written · Quiz | all |
| Hands-on type | Code · Notebook · SQL (shown when Hands-on is on) | all |
| Language | C++ · Python (coding tasks) | all |
| Level | 1 · 2 · 3 | all |
| Mine | Not tried · Tried · Passed | all |
| Skill, Topic | menus. Topic lists the chosen skill's topics | none |
| Sort | Course order (skill, topic, level) · Recently tried | Course order |

What "Mine" means for each item:

- **Not tried:** no answer (an editor run is not an answer) and not shown as a worked example.
- **Tried:** answered, nothing passed yet. A submission still grading counts here, tagged "Grading".
- **Passed:** an MCQ answered right, a written answer at half marks or more, or a hands-on task at 70% or more
  (`answers.passes`).

Every filter lives in the URL (`/practice?scope=all&kind=practical&level=2&mine=new&q=join`), as Mastery keeps its
tab, so a filtered view can be linked to, and Back works. Other pages can link to a filtered view later, for
example Mastery's "Hands-on (3)" to `/practice?topic=<id>&kind=practical`.

**Results.** Grouped by topic in course order. A group's header shows the topic, its skill and its state (the
same `state_label` as Mastery), its quiz count with how many are new, and **Take a check** when it has MCQs.
Each row shows a mark (○ not tried, ✓ passed, ✗ tried), the level, the kind (with language or case), the
student's last result, and the action from the table in section 2. 50 rows a page, then **Show more**.
"Recently tried" drops the grouping and lists items by the student's last answer.

**Empty states.**
- "No questions match. Clear filters."
- With My goal on and nothing in the goal: "Your goal has no questions yet. Show all topics."

**SQL story chapters** open where the topic task list opens them today, `/practice/q/<id>`, whose strip links to
the case. Once the case room (docs/assessment/sql-game/sql-case-room.md) lands, they open there.

## 4. API

### 4.1 `GET /api/me/practice/library`

Query: `q`, `scope` (`goal` | `all`), `kind`, `software`, `language`, `level`, `mine`, `skill`, `topic`,
`sort` (`course` | `recent`), `offset`, `limit` (≤ 100, default 50). Multi-choice filters repeat the key
(`kind=written&kind=practical`).

```json
{
  "total": 950,
  "offset": 0,
  "items": [
    {
      "id": "sql-core-placement-leak-04", "kind": "practical", "software": "sql", "languages": [],
      "title": "Who saw the list first", "level": 2,
      "topic_id": "core_data.sql_querying", "topic_name": "SQL querying",
      "skill_id": "core_data", "skill_name": "Data", "in_goal": true,
      "story": { "case_id": "placement_leak", "case_title": "The Placement Leak", "chapter": 4 },
      "mine": { "state": "new", "score": null, "at": null, "grading": false, "example": false },
      "action": "open"
    }
  ],
  "topics": { "core_data.sql_querying": { "state": "learning", "state_label": "In progress", "mcq": 12, "mcq_new": 8 } },
  "facets": {
    "kind": { "practical": 214, "written": 96, "mcq": 640 },
    "software": { "code": 190, "notebook": 6, "sql": 18 },
    "language": { "cpp": 180, "python": 172 },
    "level": { "1": 260, "2": 330, "3": 360 },
    "mine": { "new": 801, "tried": 61, "passed": 88 },
    "skill": [{ "id": "core_data", "name": "Data", "count": 95 }],
    "topic": [{ "id": "core_data.sql_querying", "name": "SQL querying", "count": 41 }]
  }
}
```

(The ids and counts above are illustrative.)

**Never in a row:** an MCQ's statement, options, answer or explanation; a written item's marking guide; a
practical's files or reference; a story's clue or hints. A row is the fields above and nothing else.

**How it works.** The bank is already in memory (`api.bank`). Phase 1 adds a cached index to `Bank`: one row per
question with its names, domain and a lower-cased search string. It is built in `bank.build`, so
`bank.reload()` resets it with the bank. A request filters and counts that list in Python (4,132 rows, well under
a millisecond) and makes two queries for the student:

```sql
-- what the student has done with each question (an editor run is not an answer)
SELECT question_id, kind, max(at) AS at, max(score) AS best,
       bool_or(correct) AS passed_mcq, bool_or(status = 'pending') AS grading
FROM attempts WHERE user_id = %s AND context <> 'run'
GROUP BY question_id, kind
```

…plus `answers.examples` (worked examples count as seen). Topic states come from one `student_state` call, only
for the topics on the page. `Bank` gains `domain` (it is in every record and dropped today).

### 4.2 Reviewing and re-answering an MCQ

- **`GET /api/me/questions/{id}`** for an MCQ: today a 404. Now, if the student has **met** it
  (`answers.met`: answered, or seen as a worked example), it returns the question as for any item, plus
  `review: { answers: [{ option_id, correct, counted, at }], correct_option_id, explanation }`. If they haven't,
  it returns `409 "This question comes up in a check first"`, with no statement.
- **`POST /api/me/questions/{id}/mcq`** `{ option_id, response_ms }`: only for a met MCQ (409 otherwise). Saved
  through `answers.save_mcq` with context `practice`. `verdict` makes it a repeat, so it never counts. It returns
  the grading and the explanation, as a check's answer does.

The question page (`/practice/q/<id>`) shows an MCQ in this review mode, so the library has one place to open any
item.

## 5. Files

**API**
- `apps/api/src/api/bank.py`: `Question.domain`; the library index on `Bank`, built in `build`.
- `apps/api/src/api/routes/practice.py`: `GET /practice/library`; `GET /questions/{id}` for met MCQs;
  `POST /questions/{id}/mcq`.
- `apps/api/tests/test_practice_library.py` (new): see section 6.

**Web**
- `apps/web/src/pages/practice/index.tsx` (new): the page; filters in the URL (`useSearchParams`).
- `apps/web/src/pages/practice/question.tsx`: an MCQ in review mode (answers, explanation, Answer again).
- `apps/web/src/lib/learn.ts`: `LibraryItem`, `Library`, `learnApi.library(params)`,
  `learnApi.answerMcq(id, option, ms)`.
- `apps/web/src/layouts/app-layout.tsx`: the sidebar item.
- `apps/web/src/main.tsx`: `/practice` to the page instead of the redirect. `/practice/:topicId` still opens that
  topic's check.
- `apps/web/src/styles/practice.css`: the filter bar, chips with counts, topic headers and rows.

**Docs, when built**
- This file: status to built, and what differs from the plan.
- `docs/assessment/question-bank.md`: a line under "What is in it" and the new files under "Files".

## 6. Phases

1. **API.** The index, `GET /practice/library` with search, filters, facets, sort and paging. Tests:
   - every filter alone and combined;
   - facet counts ignore their own filter;
   - search needs every word;
   - My goal matches `required_levels`;
   - "Mine" states from attempts, runs ignored, worked examples count as seen;
   - **no row carries an MCQ's options, answer or explanation**, or a story's clue or hints.
2. **The page.**
   - Sidebar item, route, search, filters and URL state.
   - Grouped results, Show more, empty states.
   - Light and dark, phone width.
   - Checked in a browser against the test DB with fake data. Nothing reaches the dev API.
3. **MCQ review.** The two endpoints in 4.2 and the review mode on the question page. Tests:
   - an unmet MCQ gives 409 and no statement;
   - a met one gives its answer and explanation;
   - "Answer again" is saved and never counted, and the next check's unseen pool is the same before and after.
4. **Links in.** Mastery's skill-atlas panel and the task list link to filtered views. The dashboard's "practice"
   suggestions can point here too.

## 7. Decisions to make before phase 1

1. **Quiz questions.** *Recommended:* listed, opened only after they've been answered in a check (section 2).
   *Alternatives:*
   - (a) Open any MCQ as practice that never counts. Opening one takes it out of the checks, so browsing uses up
     the checks.
   - (b) Don't list MCQs at all. Show a quiz count per topic instead. That is simpler, but it isn't "all the
     questions", and there's no review.
2. **Default scope.** *Recommended:* My goal, with All topics one click away. All 4,132 items by default would
   bury the student's own topics under AI-ML's 2,790.
3. **Read and leave, for written and hands-on items.** Opening a task's page records nothing, so a student can read
   a written item, look things up, and come back for a first answer that counts. This is true today. The library
   only makes it easier.
   - *Recommended:* leave it for now, and log opens (`question_opened` events) to see whether it happens.
   - *Stronger:* count an opened written item as seen, which takes it out of checks. Written items are thin outside
     AI-ML: SDE 33, CBF 32, Chemical 25.
4. **Search in statements.** *Recommended:* titles and names only in phase 1. Add statement search for written and
   hands-on items later if students ask for it. Never for MCQs.
5. **The name.** "Practice" (recommended: the URL is already `/practice`) or "Question bank".
6. **The topic task list** (`/practice/tasks/<topic>`). Keep it as is (recommended for phase 1, since Mastery
   links to it), or redirect it to `/practice?topic=<id>&kind=practical&kind=written` once the library is built.

## 8. What this does not change

- Which answers count, and how checks pick their questions (`api/answers.py`, `api/checks.py`, docs/assessment/mastery-checks.md).
- The grader, the question pages' editors and submit flow, the SQL case list and the case room.
- The question bank and its seed (docs/assessment/question-bank.md). The page reads what is there.

## 9. As built (5 Dec 2026)

### 9.1 Where it lives

- `apps/api/src/api/library.py`: the list (`index`, kept on `bank.Bank.library` so `bank.reload()` drops it), what
  the student has done (`mine`), the questions sealed in a running check or timed set (`sealed`), and the search with
  its facet counts (`search`, `recent`). Plain functions, tested without a database.
- `apps/api/src/api/routes/practice.py`: `GET /api/me/practice/library`; `GET /api/me/questions/{id}` for a met MCQ
  (`review`); `POST /api/me/questions/{id}/mcq`.
- `apps/api/tests/test_practice_library.py`: 9 tests on the fixture bank, 5 against the throwaway database.
- `apps/web/src/pages/practice/index.tsx`: the page. `apps/web/src/pages/practice/question.tsx`: `McqReviewCard`.
  Styles at the end of `apps/web/src/styles/practice.css`. The sidebar item is in `layouts/app-layout.tsx`, the route
  in `main.tsx`.

### 9.2 Where it differs from the plan

- **Sealed questions.** An MCQ answered inside a check that is still open (or grading), or inside a timed set whose
  time hasn't run out, can't be reviewed or answered again until that ends. Its row says "Shows when your check ends"
  and the question returns 409. Both screens promise "the answers come at the end", and the review would break that.
- **Each row says what its button does** (`action`): `open`, `review`, `sealed`, or `check` (an unmet MCQ, no button).
- **Story chapters open on their own page.** The case room (`/practice/cases/<case>`, which landed the same day) is
  its own row under Type "SQL case rooms": see below. Debriefs open the question page, as the case room links them.
- **Back keeps the filters.** Items opened from the page get the page's address in the router's state, and the
  question page's "Back to Practice" returns there.
- **No `domain` on `Question`.** The skill menu already narrows by area, so no domain filter was needed.
- **`mine.example`:** an MCQ shown only as a worked example counts as tried and reads "Seen as a worked example".
- **Topic order** is the knowledge base's: skill name, then the topic's order in its skill. Inside a topic: level,
  then hands-on, written, quiz.
- **The filters stay in place.** Every choice always shows, even with nothing in it yet (DWSIM, FreeCAD, OpenFOAM,
  C++ in most goals): a choice the other filters rule out stays where it is, greyed out at 0. The response also has
  `most`, each filter's counts over every topic before scope, search and filters. Each count sits in a slot as wide
  as its `most`, so a count that changes, or a change of scope, never moves the chips after it. The search box and
  the menus sit on fixed grid columns, and the menus draw their own arrow.
- **Type is a menu, and sorting is gone.** The menu that sorted (course order, recently tried) is now Type: Code,
  SQL, SQL case rooms, Notebook, DWSIM, FreeCAD, OpenFOAM. The list is always in course order; the API still takes
  `sort=recent`, but the page no longer offers it.
- **SQL case files open as questions; SQL case rooms are the cases.** Every SQL task is a chapter of a SQL case.
  Under Type "SQL", or no type, a chapter opens on its own question page, which links to its case room. Type "SQL
  case rooms" (`case_room`, the same chapters as a filter) shows each case as one row instead. The page folds the
  case's chapters into it, takes its progress from the SQL cases data (`/api/me/practice/cases`), and opens its case
  room. The Type menu counts cases there, not chapters, and the page asks for every chapter at once.
- **One trail for every practice page** (`lib/crumbs.ts`). The Practice page has none, like Mastery. Every page
  under it starts with Practice:
  - a topic's hands-on tasks, a check and a question: Practice / skill / topic / what the page is;
  - a SQL debrief: Practice / SQL cases / the case;
  - a timed set: Practice / Timed sets / what it's for.

  The skill and the topic open the Practice page filtered to them. Items have one name everywhere (`ITEM_LABEL`). A
  check, at `/check/<id>`, keeps the trail on its result too, and lights Practice in the sidebar.
- **Not built:** phase 4 (links into filtered views from Mastery and the task list), and logging opens (decision 3).

### 9.3 Checked

- `uv run pytest` on the throwaway database: 771 passed, 1 skipped, the 14 new tests included. The new tests check
  that a row never carries an MCQ's options, answer or explanation, and that re-answering a met MCQ doesn't change
  `answers.met`.
- In a browser on a throwaway database holding the real bank (4,132 items), with every API call sent to it and none
  reaching the dev API:
  - My goal (851 in 24 topics for a data-scientist goal);
  - search ("regression": 81 in 10 topics);
  - Hands-on + Python;
  - Mine;
  - review and Answer again;
  - Back with the filters;
  - an unmet MCQ refused;
  - All topics with Recently tried and Show more;
  - dark mode, and a 390 px phone.
