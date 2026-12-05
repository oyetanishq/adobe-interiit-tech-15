<!-- Agent: Write resume/JD/explain templates (general-purpose). Writes out/templates.json -->

Read the brief at questions-generator/part-c/BRIEF.md and follow it exactly. Read docs/assessment/ai-interviewer.md section 2.3 and docs/assessment/ai-interviewer-explained.md section 5 (in the repo) closely: you are writing the TEMPLATES.

Write 13 templates to questions-generator/part-c/out/templates.json . Every template: `tracks: ["any"]`, an `id` starting `tpl-`, `slots`, and every example with `"from_task": true`. Slot values are filled at interview time ONLY with words quoted from the student's resume or the job description, so the checks must read naturally with any project or technology name substituted. Write the examples about a concrete made-up project (e.g. a campus food-ordering app using Redis, or a crop-disease classifier, or a heat-exchanger design project), but the checks themselves stay generic with slots.

`round: "resume"` (slots from project, tech, claim, org, role):
1. tpl-resume-project-deep-dive — slots [project]: what {project} does, and your own part in it.
2. tpl-resume-tech-choice — slots [project, tech]: "In {project} you used {tech}. Why {tech}, and what else did you consider?" (the design doc gives its checks: choice.need, choice.alternative, cost.downside, cost.scale; use them).
3. tpl-resume-hardest-bug — slots [project]: the hardest bug or problem in {project}, and how you found it.
4. tpl-resume-metric — slots [project]: how you knew {project} worked: what you measured.
5. tpl-resume-redo — slots [project]: what you would do differently if you started {project} again.
6. tpl-resume-scale — slots [project]: what breaks first if {project} had ten times the users or data.
7. tpl-resume-data — slots [project]: where the data in {project} came from and how you checked it (for data/ML projects).
8. tpl-resume-team — slots [project]: who did what in {project}, and one disagreement.
9. tpl-resume-internship — slots [org, role]: your impact as {role} at {org}.
10. tpl-resume-claim — slots [claim]: "Your resume says: {claim}. Walk me through it: what exactly did you do?" (checks: specifics of their own action, a number or result, a limitation).

`round: "jd"`:
11. tpl-jd-why-role — slots [role]: why this {role} role, and what you'd bring in the first three months.
12. tpl-jd-gap — slots [skill]: "The role asks for {skill}, and your profile doesn't show it yet. How would you get productive in it in two weeks?" (checks: a concrete learning plan with resources/steps, a small project to prove it, how they'd ask for help, how they'd know they're productive).

`round: "explain"`:
13. tpl-explain-solution — slots [task]: "Walk me through your solution to {task}: the idea, why it is correct, its time and memory cost, and one edge case." Set `"lead_in": false`. At marking time the marker is also given the task's reference solution (editorial), so checks may say "consistent with the reference solution, or another correct approach". Criteria: approach (idea, why correct), cost (time complexity matching their approach, memory), edges (names one edge case and how the code handles it; how they tested it). Examples about a concrete task (e.g. "Interval scheduling: maximum non-overlapping meetings").

Only write your own draft file. Validate with the dry run as the brief says.
