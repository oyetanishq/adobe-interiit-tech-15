# AI Interviewer (Interview Studio): the questions, how answers are marked, and the plan

Status: **built** (5 Dec 2026). Written as the plan (4 Dec 2026); where the build differs, the
[As built](#as-built-5-dec-2026) section at the end says so and wins.

## In short

Interview Studio offers five kinds of interview. Each can include graded technical rounds.

| Mode | The student gives | Who builds the interview |
|---|---|---|
| **Resume grill** | A resume (PDF or text) | The model reads the resume and returns its projects and skills, each with a quote from the resume. Code checks every quote, then chooses the questions. |
| **HR round** | A track: SDE, AI-ML, Chemical core, Finance or Business | Code alone. Questions come from the new interview seed. |
| **JD interview** | A job description (pasted or a PDF) | The model reads the description and returns the skills it requires, each with a quote. Code checks them, then chooses the questions. |
| **Opportunity interview** | One item from `opportunities.json` | Code alone. The opportunity already lists the skills and levels it needs, and its type sets the format. |
| **DSA round** | Topics, a level, 1 to 3 problems, minutes for each | Code alone, from the student's choices (not their estimates). Timed coding problems in an editor inside the call, then "explain your solution" out loud. |

Graded rounds, used inside any mode: **rapid-fire MCQs**, a **coding, SQL or notebook task** marked by the grader
with hidden tests, and **written technical answers** marked against a guide.

**One rule runs through all of it:** the model writes and reads, and code chooses the questions and counts the
points. The doubt session says this about mock interviews directly:

> "Simply passing the data to an LLM and asking it to grade is not acceptable. The method should be consistent
> and, to a reasonable extent, deterministic." (`docs/research-report/research-notes/doubt-session-qna.txt`, line 77)

So every question comes from one of three places, and each place has a fixed marking guide written before any
interview runs:

1. **The question bank** (technical). The questions and guides already exist and are already marked.
2. **A new interview seed** (HR, motivation, pitch, case and situational questions). It is written once, offline,
   in the bank's written-item format, so the existing marker works on it unchanged.
3. **Question templates with slots** (resume grill and JD probes). Their checks are fixed text. The slots, such as
   `{project}` and `{tech}`, are filled only with words that really appear in the resume.

The model's jobs:

- read the resume or JD into a fixed format;
- add one sentence of context to a question ("You mentioned Redis in your caching project.");
- tick checks and quote the answer.

Code's jobs:

- check every quote the model gives;
- choose every question and follow-up;
- count every point;
- set every band and verdict.

---

## 1. What we already have

| Piece | Where | How the interviewer uses it |
|---|---|---|
| Marking-guide format: 2 to 4 criteria, each with 2 checks (`earns`, `not_enough`), plus three marked example answers (strong, middle, weak) | `data/seed/questions/*.jsonl`, `marking` | The interview seed uses exactly this format |
| The guided marker: the model ticks checks and quotes the answer, and code counts a check only if its quote is really in the answer | `llm.guided_reply`, `llm.score_checks` | Marks every written and spoken answer |
| Marking twice, where a point counts only if both runs give it | `llm.agree`, `llm.grade_written_twice` | For answers that count toward mastery |
| The `from_task` flag on examples ("written for another task of the same type: it shows how strict to be") | `llm.guided_reply` | Templates share example answers |
| 2,720 MCQs, 679 written items, 722 practicals (code, notebook, sql, dwsim and others) | the bank | The technical rounds |
| A grader with hidden tests that makes no outside calls | `apps/grader`, `apps/executor` | The coding, SQL and notebook rounds |
| Timed sets, including a three-question written `interview_set` worth 45 minutes, and `GOAL_BARS` | `api/sets.py` | A passed interview can count as an `interview_set` (see §6.4) |
| BKT with a separate guess and slip for each kind of item, and the "produce" rule | `docs/assessment/mastery-checks.md` §2.4 | Technical answers in an interview become ordinary evidence |
| Paste and rush detection | `docs/assessment/mastery-checks.md` §2.7 | The same rules apply in an interview |
| 80 opportunities, each with `required` skill levels, `exercises` and `type` | `data/seed/opportunities.json` | The opportunity mode needs no model to read its input |
| Speech to text inside the browser (Moonshine), so no audio leaves the page | `apps/web/src/components/buddy/dictation.ts` | Voice mode stays within the egress rule |

### 1.1 What is missing (the content work)

| Gap | Today | Needed |
|---|---|---|
| HR, behavioural, motivation and pitch questions | **0** | About 125 items (§7) |
| Resume and JD question templates | **0** | About 12 templates |
| Opportunity formats (proposal pitch, case interview and others) | **0** | About 24 items over 8 formats |
| An "explain your solution" guide for each practical | **0** | One per practical used in interviews. Start with about 300 DSA items. |
| Written technical items outside AI-ML | SDE 33, CBF 32, Chemical 25 | Enough for at least 2 per must-have skill |
| SQL practicals that are really graded as SQL | **3** | Comes from `docs/assessment/sql-game/sql-story-questions.md`. Until then, the SQL round is off. |
| A list of technology names mapped to skill ids (e.g. "Redis" to `sde_systems_and_databases`) | **none** | About 300 entries, so code does most of the mapping instead of the model |

---

## 2. Three kinds of question, and where each gets its marking guide

### 2.1 Bank questions (technical): nothing new to write

The interviewer asks a bank question as it stands and marks it as it is marked today:

- **MCQs:** code checks the chosen option against the answer key.
- **Practicals:** the grader runs the hidden tests and applies the task's marking rules.
- **Written items:** the guided marker. It marks twice when the answer counts toward mastery.

Code chooses the item. It picks:

- **the topic**, from the mode's plan (§3);
- **the level**, from the student's estimate for that topic (`question_levels.py`);
- **the item**, by a random pick seeded with the session id, never one the student has already answered.

The same inputs and the same session id give the same interview. A retake gets a new seed and different items
of the same kind.

The only new piece of text is a **lead-in**: one sentence the model may write in front of the question, such as
"You listed PyTorch on your resume, so:". The question itself is shown **word for word**. A reworded question
might no longer match its marking guide, so the model never rewords the question itself.

**New content: an "explain your solution" guide for each practical.** In a real interview the candidate
explains their code. After the grader marks a coding task, the interviewer asks "Walk me through your
approach and its complexity." That question is marked against a short guide made from the task's
`editorial_md`. It is written offline, like the AI-ML written items:

```json
"explain": {
  "criteria": [
    {"id": "approach", "rubric": "Explains the approach",
     "checks": [
       {"id": "approach.idea", "earns": "Names the key idea: sort by end time and pick greedily.", "not_enough": "Restates the problem or says 'I used a loop'."},
       {"id": "approach.why", "earns": "Says why the greedy choice is safe: the earliest-ending interval leaves the most room.", "not_enough": "Says it works 'because the tests pass'."}]},
    {"id": "cost", "rubric": "Knows the cost",
     "checks": [
       {"id": "cost.time", "earns": "States O(n log n) time, from the sort.", "not_enough": "States O(n), or no complexity."},
       {"id": "cost.edge", "earns": "Names an edge case the code handles: equal end times, or an empty input.", "not_enough": "Says there are no edge cases."}]}
  ],
  "examples": [ ... strong, middle, weak ... ]
}
```

### 2.2 Interview items (new seed): HR, motivation, pitch, case and situational questions

The new seed goes in `data/seed/interview/*.jsonl`, one item per line. It has its own table, `interview_items`,
synced at startup the way `questions` is. These items are kept out of the question bank on purpose: the bank
requires every question to belong to a roadmap topic, and "tell me about a conflict" belongs to none.

The `marking` block has the bank's exact format, so `llm.guided_reply`, `score_checks` and `agree` work on it
unchanged.

```json
{
  "id": "hr-chemical-ownership-01",
  "round": "behavioural",
  "competency": "ownership",
  "tracks": ["chemical"],
  "level": 2,
  "time_s": 180,
  "statement_md": "Tell me about a time something went wrong in a lab, a plant visit or a project because a step was skipped or a reading was ignored. What did you do?",
  "marking": {
    "criteria": [
      {"id": "context", "rubric": "Sets the scene briefly and specifically",
       "checks": [
         {"id": "context.specific", "earns": "Names where it was (which lab, unit or project) and what was at stake (equipment, a sample, a deadline, people's safety).", "not_enough": "'Once in a lab, something went wrong', with no setting or stakes."},
         {"id": "context.role", "earns": "Says what they personally were responsible for at the time.", "not_enough": "Describes only what 'the team' or 'we' were doing."}]},
      {"id": "action", "rubric": "Acts in a sensible order and explains why",
       "checks": [
         {"id": "action.first", "earns": "Says the first thing they did after noticing: stopped, made it safe, isolated it, or told a supervisor.", "not_enough": "Jumps straight to fixing the result or finishing the run."},
         {"id": "action.reason", "earns": "Explains why that step came first, e.g. safety and reporting before the schedule.", "not_enough": "Lists the steps with no reason for their order."}]},
      {"id": "result", "rubric": "Closes the loop",
       "checks": [
         {"id": "result.outcome", "earns": "Says how it ended, concretely: the run was repeated, the sample was saved, the procedure was changed.", "not_enough": "'It worked out in the end.'"},
         {"id": "result.change", "earns": "Names one specific practice they now follow because of it: a checklist, a double-check, a permit step, or a log entry.", "not_enough": "'I learned to be more careful.'"}]}
    ],
    "examples": [
      {"label": "strong", "answer": "...", "found": ["context.specific", "context.role", "action.first", "action.reason", "result.outcome", "result.change"]},
      {"label": "middle", "answer": "...", "found": ["context.specific", "action.first", "result.outcome"]},
      {"label": "weak",   "answer": "...", "found": []}
    ]
  },
  "follow_ups": {
    "action.reason": "Why that step first, rather than finishing the run?",
    "result.change": "What do you do differently now? Name one concrete thing."
  },
  "sources": ["claude-written 4 Dec 2026"]
}
```

**How to write the marking guide for one of these items.** Every behavioural guide has three layers:

1. **Structure (shared by every behavioural item).** Context, action and result, based on STAR. Two criteria at
   most. The checks look for something specific in each part, never for the part merely being present.
2. **The competency (the item's own criterion).** For example, conflict: "names the other person's view fairly"
   and "says what they gave up or agreed to". Ten competencies, each with a short list of standard checks to
   choose from:
   - ownership
   - conflict
   - failure
   - teamwork
   - leadership
   - ambiguity
   - pressure and deadlines
   - learning fast
   - ethics and integrity
   - customer or user focus
3. **The track (the wording and the examples).** The same competency asked in the track's own setting:

| Competency | SDE | AI-ML | Chemical core | Finance | Business |
|---|---|---|---|---|---|
| Failure | A bug you shipped | A model that did worse in production than offline | A deviation in a lab or plant | A number you got wrong in a model or report | A launch or campaign that missed |
| Ethics | Cutting a corner on tests or security | Bias, privacy, or leakage in a dataset | A safety rule under time pressure | Confidential information, or a conflict of interest | A misleading claim to a customer |
| Ambiguity | A vague feature request | A problem with no labels or no clear metric | Incomplete plant data | Valuation with missing inputs | A market-sizing question with no data |

**Rules for writing checks.** The `append_interview.py` script checks the ones it can; review checks the rest.

- **Something you can see in the text.** Every check must be something the marker can quote. "Shows
  confidence" is not a check. "Says what they would do differently" is.
- **One idea per check.** Each check has an `earns` and a `not_enough`. `not_enough` names the near miss that
  is most common.
- **Never reward the story being true.** We cannot verify a story, so a check judges how the answer is
  built and reasoned, not whether the events happened.
- **Never reward length.** A 90-second answer can earn every check.
- **Two follow-ups at most.** Each is written for one particular check (`follow_ups`). Code chooses which one to
  ask (§4).

**Concerns, shown but never scored.** Some things an interviewer would notice are measured by code, never
judged by the model, and they never change the score:

- The ratio of "I" to "we". Too much "we" means the student's own role is unclear.
- Answer length in words, or speaking time when spoken.
- Time to the first word.
- Pasted text, using the same rule as in `docs/assessment/mastery-checks.md` §2.7.

The report shows them as delivery notes.

### 2.3 Templates with slots: resume grill and JD probes

A resume isn't known in advance, so a resume question is a **template**. Its checks are fixed text with slots:

```json
{
  "id": "tpl-resume-tech-choice",
  "round": "resume",
  "slots": ["project", "tech"],
  "statement_md": "In **{project}** you used **{tech}**. Why {tech}, and what else did you consider?",
  "marking": {
    "criteria": [
      {"id": "choice", "rubric": "Justifies the choice",
       "checks": [
         {"id": "choice.need", "earns": "Names a concrete requirement of {project} that {tech} met: a load, a latency, a data shape or a deadline.", "not_enough": "Says {tech} is 'popular', 'fast' or 'what I knew', with no requirement of the project."},
         {"id": "choice.alternative", "earns": "Names at least one real alternative to {tech} and why it was not picked.", "not_enough": "Says there was no alternative, or names one with no reason."}]},
      {"id": "cost", "rubric": "Knows the trade-off",
       "checks": [
         {"id": "cost.downside", "earns": "Names a limit or downside of {tech} that showed up, or would show up, in {project}.", "not_enough": "Says {tech} has no downsides."},
         {"id": "cost.scale", "earns": "Says what would break or change first if {project} had ten times the users or data.", "not_enough": "'It would still work.'"}]}
    ],
    "examples": [ {"label": "strong", "from_task": true, "answer": "...", "found": ["..."]} ]
  },
  "follow_ups": {"choice.alternative": "If you started {project} again today, would you still pick {tech}?"}
}
```

**Where the slot values come from.** Only from the parse, and code checks every value:

- each value must be a quote that appears in the resume text, after the same normalising `score_checks` uses;
- a value that isn't found is dropped.

So the model cannot make up a project, and the checks stay fixed text.

The examples are written once, for a placeholder project, and carry `from_task: true`. The marker already
reads that flag as "shows how strict to be, not what to say".

**About 12 templates:**

- **Project deep-dive:** what it does, and your part in it
- **Technology choice:** above
- **The hardest bug**
- **The metric:** how you knew it worked
- **What you'd redo**
- **Scale:** what breaks first
- **Data:** where the data came from, and how you checked it (AI-ML)
- **Teamwork in the project:** who did what
- **Internship impact**
- **A claimed skill, one level deeper:** this hands over to a bank question (§3.1)
- **The gap:** "the JD asks for X; you haven't used it. How would you learn it in two weeks?"
- **Why this role**

---

## 3. The modes

Every mode builds a **plan**: an ordered list of turns, saved before the first question. The interview then
follows the plan. Only the follow-ups change it, and code chooses those too.

### 3.1 Resume grill

1. **Read the resume.** A PDF becomes text on our own server (`pypdf`), and nothing else leaves it. The model
   reads the text into a fixed shape:
   ```json
   {"projects": [{"name": "quote", "techs": ["quote"], "claims": ["quote"]}],
    "skills":   [{"text": "quote", "skill_id": "sde_systems_and_databases"}],
    "experience": [{"org": "quote", "role": "quote", "claims": ["quote"]}]}
   ```
   Code keeps a value only if its quote is in the resume and its `skill_id` exists. The list of technology names
   maps most names to skills in code; the model's mapping is used only for names the list doesn't have.
2. **Plan (code).** 6 to 8 turns:
   - 1 **pitch** ("walk me through your resume"), from the interview seed;
   - 2 or 3 **project templates**, on the projects with the most techs and claims;
   - 2 or 3 **claim checks**: for each of the strongest claimed skills, a bank question on that skill's most
     advanced topic at the student's level (written, or a short practical);
   - 1 **behavioural** item, from the track the resume points to.

   For each claim, the report says whether it **held up** (§6.2).
3. **Ask, mark and report**, as in §4 to §6.

### 3.2 HR round (SDE, AI-ML, Chemical core, Finance, Business)

There is no input to read: code builds the whole plan.

- 1 pitch ("tell me about yourself")
- 1 motivation question ("why this field?" or "why this role?")
- 3 behavioural items, from three different competencies
- 1 situational item, specific to the track ("a reactor's temperature is drifting at 2 a.m. …", "your model's
  accuracy dropped 8 points overnight …")
- An unscored close: "Any questions for us?"

Choosing the items:

- **Competencies:** the ones the student has practised least come first, so that over several rounds every
  competency gets covered.
- **Items:** never seen before by the student, chosen with the session seed.

Finance and Business both use the `cbf` bank for technical rounds, but they are **separate tracks** in the
interview seed: their questions and examples differ.

### 3.3 JD interview

1. **Read the JD.** The model returns:
   - **must-have skills** and **nice-to-have skills**: skill ids, each with a quote;
   - **competencies** the JD names, such as "ownership" or "fast-paced", each with a quote;
   - **seniority:** intern, new graduate, or experienced.

   Code drops any value whose quote or id doesn't check out. The student sees the list ("This is what we read
   from the JD") and can remove items before starting. They can only remove, never add.
2. **Plan (code).**
   - 1 pitch, plus 1 "why this role", using the template with the JD's title as the slot
   - 2 behavioural items on the competencies the JD names
   - 1 written technical item for each of the top two must-have skills
   - 5 rapid-fire MCQs across the must-have skills
   - 1 practical on the must-have skill with the most practicals in the bank
   - 1 "gap" template for each must-have skill the student has no evidence on
3. **The fit report** adds readiness on the JD's own skills. It is the same calculation as
   `opportunity_fit`, applied to the skills read from the JD instead of an opportunity's `required` list.

### 3.4 Opportunity interview

Nothing to read: `opportunities.json` already lists `required` skills with their levels, and `exercises`.
The opportunity's `type` sets the format:

| Type | Format | What is in it |
|---|---|---|
| Open-source programme (GSoC and others) | Proposal pitch | Pitch your project idea (seed item), an "explain a design choice" template, 1 practical on a required skill |
| Coding competition | Timed screen | 2 or 3 DSA practicals under the clock. No HR questions. |
| Hackathon | Idea pitch | Pitch, a trade-off question ("you have 24 hours: what do you cut?"), 1 practical |
| Case competition, consulting project | Case interview (cbf) | A case item with numbers (market sizing, profitability), marked by checks; a structured answer earns the points |
| Fellowship, research programme | Research interview | Motivation, "explain a concept to a non-expert" (a bank written item), "a result that surprised you" |
| Plant-design contest, simulation challenge | Design review | A process-design written item, a safety question, 1 numerical practical if the bank has one |
| Investment challenge | Pitch a stock | A thesis, its risks and its valuation, marked by checks; MCQs on markets |
| Institute project, internship | Standard | Pitch, 2 behavioural items, 1 technical item on each required skill |

The levels in `required` set the technical level directly: a required level of 3 asks level-3 items.

---

## 4. How one turn runs

```
plan ─► ask ─► answer ─► mark ─► follow-up? ─► mark ─► next turn … ─► report
(code)  (lead-in by     (model ticks, code counts)  (code picks;
         the model)                                  at most one)
```

1. **Ask.** Show the item word for word, with the model's lead-in in front if the item allows one. The timer
   starts.
2. **Answer.** By text, or by voice through the speech model in the browser. The answer is the transcript, and
   the student can correct it before sending.
3. **Mark.**
   - Written and spoken answers: `guided_reply` and `score_checks`. If the answer counts toward mastery (a bank
     item), it is marked twice with `agree`, with the bank's strict prompt.
   - Interview Studio's own items (pitch, HR, resume, JD, explain) use the spoken prompt, `guided_reply(spoken=True)`
     (`llm.SPOKEN_MARKER`): the answer was usually spoken and transcribed, so grammar, fillers, false starts and
     misheard words are ignored and a point said informally counts. The model may also say a point is there only
     **"partly"** (an alternative named with no reason): half a point, counted by `score_checks(partial=True)`.
     The quote rule is the same, and a check's NOT ENOUGH line still decides what is no point at all.
   - MCQs and practicals: as in the bank.
4. **Follow-up (code).** Take the item's `follow_ups`, keep those whose check was **missed**, and ask the first
   in the order of the criteria; failing that, the first whose check was made only partly. If none is left, there is
   no follow-up. There is at most one per item, as in a
   real interview. The follow-up text was written offline; the model may only add a short reference to what the
   student said.
5. **Mark the follow-up**, against the checks missed or made only partly. A check earned in the follow-up counts
   **three quarters** (`report.FOLLOW_UP_CREDIT`), and each check keeps the better of the two answers. So a full first
   answer still scores higher than a prompted one. The marker reads the first answer as context, so "that project"
   makes sense, but a point's quote must come from the follow-up answer.
6. **Next turn.** The plan doesn't change. The interview ends when the plan runs out or the time is up.

**Built as an agent graph.** The flow fits LangGraph naturally:

- the nodes are `parse`, `plan`, `ask`, `mark`, `follow_up` and `report`;
- `ask` pauses with `interrupt()` while the student answers;
- a Postgres checkpointer lets a student leave and come back to the same interview.

Every branch is decided by code, so a plain state machine stored in Postgres would also work. LangGraph is
worth it for pausing and resuming, and because the graph is visible to judges. In both cases the tables in §8
are the record.

If LangGraph is used:

- call LiteLLM inside the nodes;
- set `LANGCHAIN_TRACING_V2=false`;
- never set `LANGSMITH_API_KEY`. LangSmith tracing would be an outside call.

---

## 5. The graded rounds: DSA, AI-ML, SQL and others

| Round | Items | Marked by | Time |
|---|---|---|---|
| **Rapid-fire** | 5 to 8 MCQs, levels from the student's estimates | Code, against the answer key | 60 s each |
| **Coding** | 1 or 2 practicals, then "explain your solution" | The grader's hidden tests, then the explain guide | 25 to 40 min |
| **Written technical** | 1 or 2 bank written items | The guided marker, twice | 5 to 8 min each |

Which practical comes from which bank, by track:

| Track | Coding round | Notes |
|---|---|---|
| SDE | CSES DSA (`cses.jsonl`, C++ or Python) and SDE code tasks | 300 DSA tasks are ready now |
| AI-ML | AI-ML code and notebook tasks (126 code, 148 notebook) | ML written items for the explain part |
| SQL (any track) | `software: sql` practicals | Off until `docs/assessment/sql-game/sql-story-questions.md` is built: today only 3 exist, and one cannot pass |
| Chemical core | Numerical code and notebook tasks (48) | DWSIM is too slow for a live interview; use it only in the opportunity mode's design review |
| Finance, Business | `cbf` notebook tasks (26), plus a case item with numbers | |

---

## 6. Scores and the report

### 6.1 Counting (code)

- **Item score:** the checks' credit divided by the checks in the guide (1 a check, ½ for one made only partly,
  ¾ of that for one earned only in the follow-up); 1 or 0 for an MCQ; the grader's marks for a practical.
- **Skips** are counted but not scored: every score averages the questions answered, as with a question not
  reached. A skip still shows (per round: "2 answered · 1 skipped"), keeps the signal from Ready, and a skipped
  question is in the next steps.
- **Except a coding task** (`report.zero`). Skipped, it scores 0 in any interview: a wrong submission scores 0, so
  skipping must not beat trying. A DSA round is scored out of every problem chosen, so a problem not reached (the
  interview was ended first) scores 0 too ("1 not reached (scored 0)"). Ending the interview during a hands-on task
  closes it as its time running out would: its best submission so far counts, or it scores 0 (`run.finish`; before
  this, submissions made without pressing "I'm done" were thrown away). The room's "End the interview" says so.
- **Round score:** the mean of its answered items (a round only skipped is listed with no score).
- **By competency** (HR) and **by skill** (technical): the mean over every interview so far, so the student
  sees a trend.
- **Bands**, from fixed cut-offs:

| Band | Score |
|---|---|
| Strong | 0.75 or more |
| Good | 0.50 to 0.75 |
| Developing | 0.25 to 0.50 |
| Not yet | below 0.25 |

- **Overall signal:**

| Signal | When |
|---|---|
| **Ready** | Every round 0.70 or more, no must-have skill "not shown", and nothing skipped |
| **Close** | Every round 0.50 or more (or Ready, but with a skip) |
| **Keep practising** | Anything else, and always when more questions were skipped than answered |

A must-have skill whose only question was skipped is "not shown".

The model never decides a band or a signal.

### 6.2 Did the resume's claims hold up? (resume grill and JD)

Each claim gets a verdict from its check item:

| Verdict | Rule |
|---|---|
| **Held up** | Written 0.50 or more, or practical 0.70 or more (the same cut-offs as the produce rule) |
| **Partly** | Written 0.25 to 0.50, or practical 0.40 to 0.70 |
| **Not shown** | Below those |
| **Not asked** | Time ran out first |

The report shows the resume's own quote next to the verdict: "'Built a REST API with Redis caching' → held up:
earned 3 of 4 checks on cache invalidation."

### 6.3 Feedback

- **For each item:**
  - the checks earned, with the quote that earned each one;
  - the checks missed, with their `earns` text, which says exactly what to add;
  - the model's 2 or 3 sentences of feedback, which `guided_reply` already returns.
- **Delivery notes** (code): "I" against "we", length, time to the first word, and pasted text.
- **Next steps:** for each weak skill, the roadmap change offered through the usual propose-then-decide flow.
  For each weak competency, three more seed items to practise.

### 6.4 What counts as evidence

- **Technical bank items** answered in an interview are ordinary attempts, saved through `answers.py` as timed
  sets are. They update the topic's estimate with the usual guess and slip for that kind of item, and a
  written answer marked twice can meet the produce rule.
- **HR items** have no topic, so they never touch mastery. They build a separate competency profile that only
  Interview Studio shows.
- **Goal bars:** an interview with at least 3 written turns whose average is 0.75 or more can count as one
  `interview_set` pass in `GOAL_BARS`. That is the same bar the set uses today.
- **Retake:** the same plan shape with a new seed, so the student meets different items of the same kinds and
  the improvement can be measured. That is also evidence for the Adaptation score.

---

## 7. Writing the content

The process copies `append_written.py` (docs/assessment/question-bank.md):

1. **Draft offline.** Claude writes the items from the competency and track tables above, three examples per
   item: strong, middle and weak. The brief and the per-batch agent prompts that wrote the seed are in
   `questions-generator/part-c/` (its README covers adding a batch).
2. **Check with a script:** `apps/api/scripts/append_interview.py FILE.json… [--dry-run]`. It checks that:
   - each item has 2 to 4 criteria, with exactly 2 checks each;
   - each check has `earns` and `not_enough`;
   - every follow-up names a real check;
   - the tracks and competency are known values;
   - every slot used in the text is declared;
   - the strong example earns every check, the middle earns some, and the weak earns at most a quarter;
   - the title is new.

   If any item fails, it writes nothing. `--remove ID…` takes items out.
3. **Mark blind.** A separate agent marks the examples without their labels. Items where it disagrees are
   reworded and marked blind again until they agree, as with the 485 AI-ML written items.
4. **Measure the marker.** Run `scripts/eval_written_grader.py` (`docs/assessment/mastery-checks.md` §3) on the interview
   examples. The target is 90% agreement on the checks, and an average score error of 0.1 or less.

**How much to write.**

| Content | Count |
|---|---|
| Behavioural items: 10 competencies × 5 tracks × 2 each | 100 |
| Pitch and motivation items: 5 per track | 25 |
| Situational items: 3 per track | 15 |
| Resume and JD templates | 12 |
| Opportunity formats: 8 formats × 3 | 24 |
| Explain guides for the CSES practicals | about 300 |
| The technology-name list | about 300 entries |

**Order of writing:** SDE first, since its DSA practicals are ready and it has the widest reach. Then AI-ML,
Finance and Business, and Chemical core.

---

## 8. Data

| Table | Holds |
|---|---|
| `interview_items` | The seed, synced at startup by content hash, as `questions` is |
| `interview_sessions` | id, user, mode, track, `opportunity_id`; the input text (resume or JD); the checked parse (jsonb); the plan (jsonb); seed, status, started, ended |
| `interview_turns` | Session and position; `item_id`, or a template id with its slots; what was shown (the lead-in and the item); the answer; timings (opened, first input, sent); `attempt_id` for bank items; the marking (jsonb); whether it was a follow-up |
| `interview_claims` | Session, the resume's quote, `skill_id` or `topic_id`, the check turn, the verdict |

**Privacy and reset.**

- The resume and JD text are kept only with their session.
- The PDF itself is not stored.
- A reset deletes all four of a student's tables: the doubt session's rule is that a reset clears everything.

---

## 9. Staying within the rules

- **Egress.**
  - The resume and JD text go only to the configured model (LiteLLM).
  - PDFs become text on our own server.
  - Speech to text runs in the browser (Moonshine, already built for the buddy and captions).
  - Spoken questions use `speechSynthesis`, only with voices where `localService === true`; other voices send
    the text out.
  - No LangSmith.
- **No model configured.**
  - These still work: the HR round, the opportunity interview and the graded rounds. Questions are shown word
    for word, and MCQs and practicals are marked by code.
  - Written answers are saved but not marked, and the screen says so.
  - Resume and JD reading is unavailable, so those two modes can't be started; the page says why.
- **Consistency.** The same inputs and the same seed give the same plan and the same questions. Marking runs at
  temperature 0, every check needs a quote, and answers that count toward mastery are marked twice.

### Still to decide

1. ~~A check earned in a follow-up: half credit (proposed) or full?~~ Three quarters: half felt too harsh in use.
2. Does an interview count toward `GOAL_BARS` (proposed in §6.4), or only toward the competency profile?
3. Keep the resume text with the session (proposed), or keep only the checked claims?
4. Finance and Business: two separate tracks (proposed) or one?

---

## 10. Order of work

| Phase | What | Why first |
|---|---|---|
| 1 | The seed format, `append_interview.py`, the `interview_items` sync; 40 SDE items written and marked blind; the marker eval | Everything else depends on the content and on a marker shown to be accurate |
| 2 | Sessions, turns, the ask → mark → follow-up loop; the **HR round** and **opportunity interview** (no reading step); text only; the report | Two whole modes with no reading of resumes or JDs |
| 3 | The graded rounds: rapid-fire, coding with the grader, explain guides for CSES | Reuses the grader; the strongest technical demo |
| 4 | The **JD interview** and **resume grill**: reading, quote checks, the technology-name list, templates, claim verdicts | The most model work, built on everything above |
| 5 | Voice (in-browser speech in and out), delivery notes, the retake trend, the other tracks' content, practice interviews between peers in Study Circles | Polish and reach |

## Files (planned)

- `data/seed/interview/{hr,templates,formats}.jsonl`: the interview seed
- `data/seed/interview/tech_aliases.json`: technology names mapped to skill ids
- `apps/api/scripts/append_interview.py`: checks the items and appends them to the seed
- `apps/api/src/api/interview/`: `items.py` (sync), `parse.py` (resume and JD), `plan.py`, `turns.py`
  (ask, mark, follow-up), `report.py`, and `graph.py` if LangGraph is used
- `apps/api/src/api/routes/interview.py`: the endpoints
- `apps/api/src/api/migrations/versions/00xx_interview.py`: the four tables
- `apps/web/src/pages/interview-studio/`: choosing a mode, the interview screen, the report

---

## As built (5 Dec 2026)

All five modes are built, with graded rounds, follow-ups, speech in and out, and the report. Where this section and
the plan above differ, this section is right.

### What changed from the plan

| Plan | As built | Why |
|---|---|---|
| Seed in `data/seed/interview/` | `data/knowledge_base/questions/interview/` (`hr.jsonl`, `templates.jsonl`, `formats.jsonl`, `tech_aliases.json`), read through `settings.interview_dir` (empty means `<questions_dir>/interview`) | It sits with the question bank and ships in the image with `data/knowledge_base`. It is a folder, so the bank and the grader, which read only the top-level `*.jsonl`, skip it |
| The model writes each lead-in | Code writes lead-ins from fixed sentences and the checked quotes ("Your resume says: “…”. Let’s check the skill behind it.") | Nothing the model writes is shown as a question |
| LangGraph, maybe | A plain state machine in Postgres (`interview_sessions.status`, `interview_turns.status`) | Four states, no branching worth a library |
| `turns.py` | `run.py` (sessions, turns, marking, follow-ups) | — |
| Explain guides written per CSES problem | One template (`tpl-explain-solution`, slot `{task}`); the marker also reads the task's reference solution (`bank.Question.editorial_md`, never sent to the page) and the student's submitted code | One guide covers every task, and it is still marked against a correct approach |
| Interview counts toward `GOAL_BARS` (§6.4) | Not wired. Bank answers count toward mastery as ordinary `checkpoint` attempts; interview items don't | Open question 2 left for later |
| A timed coding screen is always two tasks | Without a grader (or with no task on the skills), it becomes a standard interview on the same skills | An interview never starts empty |
| Questions on a page, read aloud by the browser's own voices (`speechSynthesis`, `localService` only) | A full-window call with the interviewer, Russell (below): his voice is Phonon 31m generated in the browser, the answers are spoken and written down in the browser | It feels like an interview, and the browser's built-in voices vary by device and sound robotic |

The open questions in §9: **three-quarter credit** for a check earned after the follow-up (half at first); **GOAL_BARS** not wired;
**the resume text is kept** with its session (deleted with it and by a reset); **Finance and Business are two
tracks**.

Found in a live run and fixed:

- A project's name is cut where the resume's line goes on ("Optimiser (Python, Pyomo) - Course project, 2026"
  becomes "Optimiser"), so the filled-in questions read naturally (`parse.short_name`).
- The track counts the claims under work experience twice, and a tie goes to the work experience's domain: a
  chemical engineer with ML side projects gets the chemical track. The student can also change the track on the
  review screen.
- Claim checks go to skills behind a sentence the student wrote before skills only listed.

Found in use, and relaxed (the marking was too harsh on real spoken answers):

- **The quote rule threw away points the model had given.** On a long spoken answer the model joins two passages
  with "…", and a comma the recogniser put in ("repo, so") broke the match. Now punctuation, quote marks and
  fillers ("uh", "um") are left out on both sides (`llm._norm`), and a quote shortened with "…" counts when every
  piece is in the answer in order and each is at least three words, so single words can't be picked out to say
  something the student didn't (`llm.quoted`). This applies to the bank's marking too. On the 303 recorded marker
  replies it gave back 59 points, every one of which the author also gave (agreement 95.2% → 98.5%).
- **Half points and a spoken-answer prompt** for the interview's own items (step 3 above).
- **Skips** are counted, not scored (§6.1): with three of six skipped, the score could reach only 50%. A coding
  task is the exception: skipped, it scores 0.
- **A follow-up earns three quarters**, not half, and is marked with the first answer as context (steps 4 and 5).
- **"Can you repeat the question?"** was sent as the answer and scored 0. An answer of at most 12 words that only
  asks to hear the question again (`talk.asksToRepeat`) makes Russell say it again ("Sure. …"), and the answer
  starts over.

### The marker on the seed (101 items)

`scripts/eval_interview_marker.py --live` marked each item's three examples blind (an example never sees itself),
with the configured model (`openai.gpt-oss-120b` through LiteLLM):

| Measure | First (strict prompt) | Now (spoken prompt, half points, new quote rule) | Target |
|---|---|---|---|
| Answers marked | 303 | 303 | — |
| Checks where the marker agreed with the author | 95.2% | **98.1%** | 90% |
| Mean score error | 0.048 | **0.018** | 0.1 |

A half point counts as half an agreement. **PASS.** The replies are recorded in
`apps/api/tests/fixtures/interview/marker_replies.json` and replayed by the tests, so the check runs without the
model. Relaxing the marker didn't make it generous with empty answers: by the authors' own marks, strong examples
score 99% (author 100%), middling ones 51% (50%) and weak ones 3% (2%); 16 of 1,764 checks were marked "partly".
Most of the gain came from the quote rule, which had thrown away points the model rightly gave. What the examples
can't show is a messy spoken answer: on real ones the spoken prompt and the follow-up's context matter more.

### Endpoints (`apps/api/src/api/routes/interview.py`)

| | |
|---|---|
| `GET /api/me/interview` | Modes, tracks, opportunities with their selection format, skills, past interviews; whether the model and the grader are configured; `dsa`: the DSA round's topics with their problems at each level, and its limits and defaults (null with no coding problems) |
| `POST /api/me/interview/sessions` | A form: `mode`, `track`, `opportunity_id`, `text`, `file` (PDF or text, 4 MB at most), `skills` and `title` (a JD given as skills; the API still takes it, but the page only offers a pasted JD). A resume or JD returns `status: review` with what was read. The DSA round: `topics` (comma-separated topic ids; none means every topic), `level` (`easy`, `medium`, `hard` or `rising`), `count` (1 to 3), `minutes` (10 to 60), `explain`; 409 without the grader |
| `POST …/sessions/{id}/confirm` | `{remove: [keys], track}`: plans and starts |
| `GET …/sessions/{id}` | Where it stands. Opens the current question (its clock starts) and stores what it showed |
| `POST …/turns/{n}/answer`, `/follow-up`, `/choose`, `/task`, `/skip` | Answering. `task` looks for a submission made since the question opened (a timed problem: before its time ran out, with a minute's grace); `task?final=true` once a timed problem's time is up closes it, at 0 if nothing was submitted |
| `POST …/turns/{n}/hint` | `{code, language}` as they stand in the editor: the next hint on the open hands-on task, written now, as `hint: {n, text, cost}` beside the session. 409 after three, after a timed problem's time is up, or without the model |
| `POST …/sessions/{id}/finish`, `DELETE …/sessions/{id}` | End now: a hands-on task open now closes with its best submission (0 with none); questions not reached are left out of the score, except a DSA round's problems, which score 0; delete |

Errors: 404 no such interview; 409 out of turn, or a rule (no track, no model to mark); 422 a file that can't be
read; 502 the model didn't answer.

### The interview room

An interview in progress is a full-window video call (`/interview-studio/:id/room`, `pages/interview-studio/room.tsx`,
loaded only when opened). The interviewer's page (`/interview-studio/:id`) checks what was read before it starts and
shows the report after; while it runs, that address opens the room.

- **The lobby.** Camera preview, the camera and microphone to use, "I'm wearing headphones", and the two models
  loading with a progress bar. Joining is a click, which browsers need before they play audio.
- **The interviewer: Russell.** [Phonon](https://github.com/gradium-ai/xn-ptts) 31m (`phonon-tts` on npm,
  Apache 2.0) speaking with the catalogue's Russell voice (an American adult male), generated in a worker in the
  browser and streamed into Web Audio as it is generated (`voice.ts`). He says each question: a thanks for the last
  answer, a word when the round changes, the lead-in and the question, all fixed sentences in code (`talk.ts`); a
  follow-up on its own. Code, tables and formulas stay on screen ("The code is on your screen"), and a long question
  is cut at a sentence ("The rest is on your screen"). Multiple-choice options are not read out.
- **The student.** The microphone goes to the same speech worker as Study Together's captions (Silero VAD finds the
  speech, Moonshine writes it; `ears.ts`), and the words fill an answer box beside the question, which can also be
  typed into or corrected. Live captions show the sentence in progress.
- **Taking turns** (`talk.ts`, `ears.ts`), so the two voices never overlap and nothing is misheard as an answer:
  - Half duplex. While Russell speaks no microphone audio reaches the speech detector at all, so his voice from the
    speakers can't become part of an answer (the browser's echo cancellation isn't relied on). The microphone opens
    0.3 s after he stops, once the room's echo has died away, and starts from nothing: the worker drops whatever it
    had (`reset`), and words still being written from before are told apart by a marker message (`mark`).
  - Interrupting: press Space or "Interrupt" and he stops mid-word. With headphones (no echo) the microphone stays
    open while he speaks, and starting to talk stops him instead; the words are kept.
  - The end of an answer is a pause, not a sentence end. The detector ends a sentence after 0.9 s of quiet; the
    answer is sent after a further 3.5 s, or 7 s while it is under 15 words (still starting: "let me think…"), and
    never with fewer than 3 words. The last 2.5 s show a countdown; speaking again cancels it, and "Wait, I'm not
    done" leaves the answer to the "I'm done answering" button. An answer typed into is sent only by the button.
  - Before it is sent the worker finishes the sentence in progress and writes everything heard (`settle`), so the
    last words are never cut off. While it is marked the microphone is closed.
  - One tab holds an interview's room (a `BroadcastChannel`): opening it in another tab moves it there, so Russell
    never speaks twice.
- **On screen.** Multiple-choice questions are picked on screen. A coding task (C++ or Python: the DSA round, and
  the code tasks of JD and opportunity interviews) is solved in the room's own editor (see "The DSA round"); an SQL
  or notebook task opens in a new tab and "I've submitted it" checks the submission, as before. "Ask again" repeats the question on its own (without the thanks before it) and keeps what was said. Asking out
  loud ("can you repeat the question?", "sorry, I didn't catch that") does the same, and the request isn't taken
  as the answer (`talk.asksToRepeat`, at most 12 words).
- **The end.** Russell closes ("That's the end of the interview…") and the report opens. "End the interview" leaves
  early, as before.
- **Nothing leaves the page but text.** The camera is shown only to the student and nothing is recorded. Both
  models come from our own server (`public/models/phonon-31m-en` and `public/models/phonon-voices/russell.safetensors`,
  pinned to Hugging Face commits and fetched at build time by `scripts/fetch-speech-models.mjs`, ~65 MB with
  Moonshine's ~70 MB). The room is cross-origin isolated like the call page (`vite.config.ts`, both nginx configs),
  so both models run on several CPU threads; it loads fresh once if reached by an in-app link
  (`lib/isolation.ts`).
- **Without them.** If the voice can't load, questions are shown as text; without a microphone or the speech
  model, answers are typed. Delivery notes are as before: time to the first word (from when Russell stopped, 0 when
  he was interrupted) and the spoken share.

Checked end to end in headless Chromium with a recorded answer as the microphone: Russell asks, the recording is
heard only once he has stopped (it was playing during his greeting too, and none of it was taken), a pause sends it,
the follow-up is asked and answered, and after the last question he closes and the report opens; with headphones
on, the recording interrupted him within 0.2 s.

### The DSA round

A fifth mode, `dsa`: a timed coding round the student sets up themselves. Nothing is chosen from their mastery
estimates.

- **Choosing it** (`pages/interview-studio/index.tsx`, `plan.dsa_catalogue`, `plan.dsa_options`). Topics of the DSA
  skill (`sde_data_structures_and_algorithms`: 12 topics, 319 problems, 307 of them CSES; the other 12 take Python only), any number of them or
  "Any topic"; a level: easy, medium, hard, or getting harder (two problems: medium then hard; three: easy, medium,
  hard); 1 to 3 problems (default 2); 15, 20, 25, 30 or 45 minutes each (default 25; the API takes 10 to 60);
  "explain each solution out loud" (default on, off without the model). Each choice shows how many problems it
  leaves, and a level with none on the chosen topics can't be picked. Without the grader the card is greyed out and
  says why; the API refuses too (409). The choices are kept in the session's `parse` column (`kind: "dsa"`).
- **The plan** (`plan.dsa`). For each problem, code picks the nearest level to the one wanted, then a topic not used
  yet (two topics chosen: one problem from each), then a problem not met before, then one by the session's seed.
  Where the topics have no problem at the level, the nearest is taken and its `why` says so. Each problem is a
  `practical` turn in round `dsa` with `timed`, its `time_s`, `problem` (1, 2, 3) and `level`; "explain your
  solution" (`tpl-explain-solution`, marked against the reference solution and the student's code, as before)
  follows each when chosen.
- **In the room** (`room.tsx`, `coding.tsx`). The problem fills the left, the editor the middle, and Russell and the
  camera shrink to a strip on the right (a row below it on narrower windows; one column under 1000 px). Russell
  names the problem and its time, without reading it out ("Problem 1: Subarray Divisibility. It's on your
  screen…"), and coming back to it after a reload, says what's left. The editor is the practice page's CodeMirror
  with the problem's own languages (some take Python only), the language last chosen, and a draft per interview,
  problem and language (`lb_iv:…`), so a reload keeps the code and a practice-page draft never shows up. "Run
  samples" (Ctrl or Cmd + Enter) shows each sample's input, expected output and output; "Submit" runs the hidden
  tests, through the same endpoint as the practice page, so a submit is an ordinary practice attempt. The best
  submit counts. Skip disappears once something is submitted. "I'm done with this problem" submits what changed
  since the last submit first ("Submit and finish"), then waits for the grade.
- **The clock.** The header counts down: amber under 5 minutes, red under 1. Russell says "Five minutes left" and
  "One minute left" while the student is working. At zero the editor locks, what was written since the last submit
  is submitted, and the problem closes (`task?final=true`) with its best submit, or at 0 with none. The server
  enforces the same time: `check_task` ignores submissions made more than a minute after it ran out, and closes a
  problem at 0 only once its time is up.
- **Explaining it.** "Explain your solution" shows the code that was graded, read-only, beside the answer box.
  A problem skipped, or with nothing submitted when its time ran out, has nothing to explain: that turn isn't
  asked (`not_asked`, with the reason kept and shown in the report, and left out of the score).
- **Every problem counts.** A problem skipped, or not reached because the interview was ended, scores 0: solving one
  of two is 50%, never 100%. Ending the call mid-problem keeps that problem's best submission (§6.1).
- **The report.** Two rounds, "Coding problems" and "Explaining your code". Each problem lists its hidden tests
  passed, its submits, when the best was sent ("best sent at 0:20 of 15:00"), the language, the level and the
  hints it took ("2 hints, −25% (100% before them)", then the hints themselves); the choices are under the title. A
  JD or opportunity code task gets the same notes.
- **Checked end to end** against the real grader in headless Chromium: a wrong run (0 of 1 samples, with the
  output), the editorial's C++ (6 of 6 hidden tests, 100%), the explanation marked with a follow-up, then a second
  problem whose clock was moved forward in the database and the page reloaded: the draft was still there, Russell
  said "less than a minute left", the code was submitted at 15:00 and the problem closed, then the report.

### Hints, and asking for things while coding

On a coding problem the student can ask Russell for a hint, out loud or with the "Hint" button in the editor's bar.
The model writes it; code decides whether one may be given, and what it costs.

- **Three per problem, each giving more away** (`interview/hints.py`). 1, a nudge: a question or an observation
  that turns attention to what matters, naming no technique, data structure or complexity. 2, the key insight; it
  may name the technique. 3, the method in words, step by step, with its time cost. None has code. Each is written
  when asked, from the statement, the reference solution (most problems have one: 209 of the 319; without it the
  model works out the approach itself), the hints already given and the code in the editor at that moment, so a
  hint can answer where the student is.
- **Code checks each reply** (`hints.check`): no code (`hints.CODE`: a code block, braces, a semicolon ending a
  line, `#include`, `def f(`, `for (`, `cin >>`, `print(`, an assignment to an index), within its length (40, 60 and 110 words) and ending on a whole sentence, and a first
  hint naming none of the giveaways (`GIVEAWAYS`: mask, dynamic programming, heap, hash map, binary search, two
  pointers, prefix sums, BFS/DFS, O(…) and so on) unless the problem's own statement does. A reply that fails is
  asked for again with the reason, twice at most; then a fixed hint for that level is given (`FALLBACK`,
  `written: false`), so a hint always comes. The student's code is passed as data, and the prompt says to ignore
  any instructions in it.
- **The cost** (`hints.COSTS`): 10% of the problem's score for the first, 15% for the second, 25% for the third,
  so 10%, 25% or 50% in all. Applied by `check_task` to the best submission's score: `score = raw × (1 − penalty)`;
  the marking keeps `raw_score`, `hints` and `hint_penalty`. The practice attempt itself is unchanged, so hints
  cost interview score, never mastery evidence.
- **Kept** in `interview_turns.hints` (jsonb, migration `0043_interview_hints.py`): `{n, text, cost, at_s,
  written}` each. The UPDATE that adds one checks the count it read, so two asked at once can't make four. The
  view sends the open task's `hints` and `hint_costs`; a reload shows them again.
- **On screen.** The button shows what the next one costs ("Hint · −15%"), "Thinking…" while one is written, and
  "No hints left" after three; it's locked when the time is up and doesn't appear without the model. Each hint is
  said by Russell ("Here's a hint. …", "Here's another hint. …", "Here's the last hint I can give. …") and stays in
  a card under the problem ("HINTS · 2 OF 3 · −25% on this problem"). The greeting mentions hints when they're on.
- **Asking out loud** (`talk.ts` `codingRequest`, `room.tsx` `onRequest`). While the student codes the microphone
  stays open, but nothing said there is an answer and nothing is sent anywhere: a short phrase (14 words at most)
  that asks for something does it, and anything else, thinking aloud included, is let go.
  - "I'm stuck", "can I get a hint", "give me a clue", "I don't know how to do this" → a hint ("I don't need a
    hint" isn't one);
  - "how much time do I have", "how many minutes are left" → "About 12 minutes left." (on an untimed task: how
    long they've been on it);
  - "can you repeat the question" → the problem's line again.
  Russell's own lines while the student codes (a hint, the time, "Five minutes left") go through `aside`: the
  microphone closes while he speaks and opens again after, so he never hears himself. Muted, the bar says to use
  the button or unmute.
- **Checked end to end** with the real model and grader in headless Chromium, the microphone a looping file
  ("Can I get a hint?", then "How much time do I have?"): hint 1 from the button ("When you move from one column
  to the next, which rows are already filled by a tile that began in the previous column?"), "About 20 minutes
  left." and hint 2 from the voice, hint 3 from the button, then "No hints left"; the editorial's code passed 10
  of 10 hidden tests and the problem scored 50%, with the three hints in the report.

### Tests

- `apps/web/tests/interview-talk.test.ts`: when an answer ends by itself (never too short, never once typed into,
  longer for a short answer), what Russell says (markdown read out, thanks, rounds, follow-ups, the greeting), and a
  request to hear the question again told from an answer.
- `apps/web/tests/segmenter.test.ts`: `talking` starts after a cough's length and ends with the utterance; `reset`
  drops what was heard without writing it; a word stuck three times in a caption is said once.
- `apps/web/tests/interview-talk.test.ts` also: a coding problem is named, not read out, with its time (or what's
  left of it, coming back); the DSA greeting (mentioning hints when there are any); "explain your solution" asked
  once; what counts as a request while coding (a hint, the time, the question again, and what doesn't: thinking
  aloud, "I don't need a hint", a long sentence) and how Russell says a hint and the time left.
- `tests/test_interview.py` (55, no database):
  - the seed meets its rules and every hash is current;
  - every track has a whole HR round;
  - a reading keeps only what is in the text;
  - plans repeat with their seed, for each mode;
  - follow-up choice (missed, then partly made), three-quarter credit, the better of two answers per check, report
    counting, skips counted but not scored (and keeping the signal from Ready), claim verdicts, rehearsal suggestions;
  - the recorded marker replay;
  - a coding task skipped, or a DSA problem not reached, scores 0 (and keeps its title); elsewhere a question not
    reached and a spoken skip are still left out;
  - the DSA round: the student's choices honoured (topics, count, minutes, explaining), problems met before last,
    the same seed the same round, choices that can't be used refused, a coding problem's report notes;
  - hints: what each costs, a reply with code refused, plain speech kept and cut at a whole sentence, a first hint
    naming a technique refused (unless the problem names it), a hint always given (the fallback after three bad
    replies).
- `tests/test_interview_api.py` (11, the throwaway database, the model replaced by one that ticks given checks):
  - an HR round with follow-ups to its report;
  - a resume read, checked and grilled;
  - a JD from picked skills (through the API) saving ordinary attempts;
  - a hands-on task answered by a submission;
  - an opportunity interview;
  - skip, finish early, delete, and the rules without a model;
  - a DSA round: refused without the grader or with a bad choice; only a submission inside the time (and its grace)
    counts; "explain your solution" shows the submitted code; a problem whose time ran out with nothing sent scores
    0 and its explanation isn't asked;
  - hints: two taken off a perfect submission leave 75%; no fourth, none after the time is up, none without the
    model;
  - a coding round scored out of every problem: one solved and one skipped is 50%; ending the call during problem 1
    (submitted, "I'm done" never pressed) keeps its best submission and scores problem 2, not reached, 0; ending it
    with nothing submitted is 0.

### Files

- `apps/api/src/api/interview/`: `items.py` (the seed, its rules, the sync), `parse.py` (PDF to text; reading a
  resume or JD; quote checks), `plan.py`, `run.py`, `report.py`, `hints.py` (writing a hint and checking it)
- `data/knowledge_base/questions/interview/`: the seed; `questions-generator/part-c/`: the brief and agent prompts that wrote it
- `apps/api/src/api/routes/interview.py`, registered in `main.py`, which also syncs the seed at startup
- `apps/api/src/api/migrations/versions/0041_interview.py`: `interview_items`, `interview_sessions`,
  `interview_turns`, `interview_claims`. `0042_interview_dsa.py`: the `dsa` mode. `0043_interview_hints.py`:
  `interview_turns.hints`.
- `apps/api/scripts/append_interview.py` (add items), `scripts/eval_interview_marker.py` (the marker test)
- `apps/web/src/lib/interview.ts`, `apps/web/src/pages/interview-studio/{index,session}.tsx`,
  `apps/web/src/styles/interview.css`; `?interview=` on a task page leads back to the interview
- The room: `apps/web/src/pages/interview-studio/{room.tsx,room.css,talk.ts,voice.ts,ears.ts,coding.tsx}`;
  `apps/web/src/lib/code-drafts.ts` (templates and the language last chosen, shared with the practice page),
  `apps/web/src/lib/isolation.ts`; the speech worker's `reset`, `mark` and `talking`
  (`pages/call/speech.worker.ts`, `segmenter.ts`); the models in `scripts/fetch-speech-models.mjs`
