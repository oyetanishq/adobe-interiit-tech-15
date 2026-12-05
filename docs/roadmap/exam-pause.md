# Exam pause: no roadmap tasks around exams

## In short

Around every exam, the roadmap gets out of the way:

```
 ... normal days | stop: no tasks (7 days) | EXAMS: no tasks | rest: no study (2 days) | ramp: 1/3 → full (5 days) | normal ...
```

Every student has it **on by default**, and changes it in **Profile → Exams and breaks** (on/off and the three day
counts). A change is previewed first (the new finish date), then applied, with Undo, like a change of daily times.

## Decisions

1. **Which exams.** The institute's mid-sem and end-sem exams (academic calendar), and the student's own exams: a
   break with `kind: "exam"` (a class test, GATE), added by telling My Buddy ("I have a class test on 12 Feb").
2. **Vacations.** A plain break (`kind: "break"`, "I'm on vacation 20 to 27 Dec") already has no tasks. One of 3 days or
   more also gets the ramp after it, but no stop before it.
3. **What stops.** Before and during an exam only roadmap tasks stop; semester study (if the student plans their courses
   here) goes on, which is what those days are for. On rest days nothing is planned at all.
4. **The ramp.** Day 1 is about a third of the usual time; it grows evenly to full time the day after the ramp ends.
5. **The work is not dropped.** Paused days just have no time, so the planner moves work later; if the goal no longer
   fits by its date, the preview says so (and how much time is missing) before anything is saved.
6. **Today says why.** When today is paused or lighter, Today's plan and the top card say so ("Exam time…", "Rest after
   your exams…", "Easing back after exams: about 47% of your usual time") instead of suggesting the next activity.

## Files

- `apps/api/src/api/roadmap/daycap.py`: `pause()` and `day_info()`, where each day's minutes are cut
- `apps/api/src/api/routes/profile.py`: `POST /me/profile/exam-pause/preview` and `POST /me/profile/exam-pause`
- `apps/api/src/api/tools.py`: `add_break` with `kind` (the buddy)
- `apps/api/src/api/migrations/versions/0033_exam_pause.py`: `learner_settings.exam_pause`, with the defaults
- `apps/web/src/pages/profile/index.tsx`: the Exams and breaks dialog
- `apps/web/src/pages/home/index.tsx`: the paused and lighter-day messages
- `apps/api/tests/test_exam_pause.py`, `tests/test_plan_consent.py`: the day rules, and preview, apply and undo
