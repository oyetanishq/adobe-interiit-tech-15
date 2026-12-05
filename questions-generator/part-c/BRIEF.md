# Brief: writing Interview Studio items (questions + marking guides)

You are writing interview questions for an AI mock interviewer in a student learning app (Indian engineering college
students preparing for placements, internships and selection rounds). Each item is a question plus a fixed marking
guide written now, before any interview runs. At interview time a language model only ticks checks and must quote
the student's answer word for word as proof; code counts the points. So the checks you write ARE the rubric.

Read these for context (do not edit them):
- The design: docs/assessment/ai-interviewer.md (sections 2.2, 2.3, 3, 7)
- A complete, valid reference item: questions-generator/part-c/example-item.json
- The validator's rules: apps/api/src/api/interview/items.py (function `check`)

## Item format (a JSON list of objects, like the reference)

- `round`: pitch | motivation | behavioural | situational | format | resume | jd | explain
- `tracks`: list of sde | aiml | chemical | finance | business, or ["any"]
- `competency`: required for behavioural: ownership | conflict | failure | teamwork | leadership | ambiguity | pressure | learning | ethics | customer. Leave it out otherwise (you may set it on a situational item if one fits).
- `formats`: format items only: proposal_pitch | idea_pitch | case_interview | research_interview | design_review | stock_pitch
- `level`: 1-3 (1 = first-year friendly, 2 = typical placement, 3 = demanding); `time_s`: suggested answer time (90-300 for spoken questions; 300-600 for a case with numbers)
- `title`: short, unique; `statement_md`: the question as the interviewer asks it, 1-3 sentences, under 1500 characters
- `marking.criteria`: 2-4 criteria (3 is typical), each `{id: snake_case, rubric: one line, checks: [exactly 2]}`;
  each check `{id: "<criterion id>.<name>", earns: what earns the point, not_enough: the most common near miss}`
- `marking.examples`: exactly three answers, labelled strong, middle, weak, each with `found`: the check ids it earns.
  strong earns EVERY check; middle earns some but not all (aim for about half); weak earns at most a quarter (usually none).
  Lengths: strong 120-220 words, middle 50-110, weak 25-60. Write them as a real Indian college student would speak.
- `follow_ups`: at most 2, `{check id: a short probing question}` for checks students commonly miss.
- Templates only (resume, jd, explain): `id` starting `tpl-`, `slots` (from: project, tech, claim, org, role, skill, task)
  used as `{project}` etc. in the statement, checks and follow-ups; every example has `"from_task": true`
  (they are written for a made-up project and only show how strict to be). Non-templates have no `id` and no slots.

## Rules for checks (the most important part)

1. Quotable: the marker must be able to copy a phrase from the answer that proves it. "Shows confidence" is not a check; "says what they would do differently next time" is.
2. One idea per check. Never "explains the problem and the fix" in one check.
3. Never reward the story being true (it can't be verified): judge how the answer is built and reasoned, not whether events happened.
4. Never reward length or polish. A 90-second answer must be able to earn every check.
5. `not_enough` names the near miss precisely (e.g. "'I learned to be more careful', with no specific practice").
6. Behavioural items use three layers: structure (context -> action -> result, ideally as 2 of the criteria), the competency's own criterion (what makes the answer show THAT competency, e.g. for conflict: "states the other person's view fairly" and "says what they gave up or agreed to"), and the track's setting (in the wording and the examples).
7. The `found` lists must be exactly right: a separate marker will mark your three examples blind and we measure agreement. For every check in `found`, the answer must contain a clear phrase of 8+ characters proving it. For every check NOT in `found`, the answer must clearly not earn it (ideally it shows the `not_enough` case). Avoid borderline cases in the examples.
8. Plain language. No em dashes inside checks is preferred; keep each `earns` under ~200 characters.

## Validate before you finish

From `apps/api` run:

    uv run python scripts/append_interview.py --dry-run ../../questions-generator/part-c/out/<your file>

It must print "N item(s) ready (dry run: nothing written)". Fix every problem it lists. NEVER run it without --dry-run,
and do not edit any file other than your own draft file. Then re-read each item once more and check rule 7 by hand:
for each example, go through every check and confirm found/not-found is unambiguous.

Reply with a short summary: the file path, how many items, and anything you were unsure about.
