# Lighter restart after a silent week, and postponed topics first

Two rules from the Personalised Learning Journey (`docs/personalisation/Personalised_Learning_Journey.html`):

- C · Semester: "After a silent week the restart is ~60% load for 2–3 days."
- D · Adapt: "Postponed topics return first."

Both are roadmap-engine rules. Nothing new is stored: both are worked out from facts we already keep
(the event log and the saved plan versions), the same way mastery is.

---

## The plain version

**Silent week.** If a student does nothing for 7 days or more, the plan should not throw a full day at them
when they come back. For their first 3 days back, the goal work for each day is cut to 60% of its usual
minutes. College work is not cut. After those 3 days the plan goes back to normal.

**Postponed topics.** A goal module is "postponed" when an accepted plan put it on a day that has already
passed, and the student has not finished it. When the plan is rebuilt, postponed modules go to the front of
the queue, oldest promise first, so missed work is not pushed behind new work again and again.

**Worked example.** Asha's plan had *Joins* on Mon 16 Nov and *Group by* on Tue 17 Nov. She goes quiet from
Mon 16 to Mon 23 Nov (8 days). On Tue 24 Nov she opens the app and accepts "Move it, keep everything".

- Postponed: *Joins* (promised 16 Nov), then *Group by* (17 Nov). They come first, before *Window functions*,
  which was planned for next week.
- Restart: she usually has 90 goal minutes a day. Tue 24, Wed 25 and Thu 26 get 55 minutes each (60%, rounded
  to 5). Friday is back to 90.
- So *Joins* (50 min) fits on Tuesday, and *Group by* (60 min) is split across Wednesday and Thursday.

---

## Decisions

### 1. Silent week → lighter restart

| Question | Decision |
|---|---|
| What counts as activity | Any engine event: `started`, `finished`, `claim`, a counted `answer`, a worked example (`method`). Opening the app or chatting is not activity. |
| What counts as silent | 7 or more days in a row with no activity, **after** the student's first activity. A brand-new student is not silent. |
| Breaks | Days inside a declared break (`profile.breaks`) don't count towards the 7. A planned break is not silence, so there's no ramp after one. |
| Return day R | The first day with activity after the silent stretch. If there's none yet, R is today. |
| Which days are lighter | R, R+1 and R+2, but only the ones from today onwards. Because R is worked out from the log, the ramp stays put across rebuilds. It doesn't disappear when the student does something on day 1. |
| How much lighter | Goal minutes × 0.6, rounded down to 5. Semester minutes are unchanged: college content is never postponed. |
| When it fits badly | If the ramp alone turns a plan that fits into one that doesn't, the ramp is dropped and the plan says why. The deadline wins over comfort. |
| Numbers | In `policy.py`: `silent_days: 7`, `restart_share: 0.6`, `restart_days: 3`. These are starting values to tune. |
| How the student sees it | The plan carries `restart: {from, to, share, reason}`. The Today and Plan pages show a line like "Welcome back: a lighter start, 3 days at 60%". `diff` reports affected modules as "moved: lighter restart after N quiet days". |
| What triggers it | A new proactive trigger `welcome_back`: a silent stretch has ended and no plan has been saved since R. Its chips are the existing replan chips. Nothing changes until the student accepts, same as every other change. |

### 2. Postponed topics first

| Question | Decision |
|---|---|
| What counts as postponed | A goal module that some accepted plan version placed with `first_day` before today, and that isn't finished or claimed. |
| Where "promised" comes from | The earliest `first_day` for the module across all of the student's `plans` versions. It's read with one SQL query over `plans.plan->'modules'`. Nothing new is written. |
| How it gets into the engine | `engine.engine_profile` adds `profile["promised"] = {module_id: date}`. Every engine entry point already takes the profile (build, replan, fit options, verify), so they all agree. |
| Ordering | In `goal_items` the sort key becomes: in progress → **postponed, oldest promise first** → weight → skill rank → … (as now). It is still a topological sort, so a module's prerequisites still come before it. A postponed module's unfinished prerequisite is pulled forward with it. |
| Compress | Unchanged. Compress may still shorten or drop a postponed COULD module. Being postponed changes the order, not the importance. |
| College content | Not affected. Semester units are scheduled by their exam dates, as now. |
| How the student sees it | The plan entry gets `postponed_from: <date>`. The UI shows a small tag, "Was due Mon 16 Nov". `diff` reason: "moved first: it was due on 16 Nov". |
| Check | `verify` adds a rule: no non-postponed goal module starts before a postponed one, unless it's that module's prerequisite. |

---

## Changes, by file

| File | Change |
|---|---|
| `apps/api/src/api/roadmap/policy.py` | `silent_days`, `restart_share`, `restart_days` |
| `apps/api/src/api/roadmap/state.py` | `State.activity_days` (the dates with any activity), filled in `build_state` |
| `apps/api/src/api/roadmap/build.py` | `restart_window(state, profile, today)` → `(R, days)` or None. `schedule()` scales `free[day]` for those days. `build_plan` drops the ramp if it alone breaks the fit. `goal_items` sort key gets postponed. Entries get `postponed_from`, the plan gets `restart`. |
| `apps/api/src/api/roadmap/replan.py` | `diff` reasons for the restart and postponed-first moves |
| `apps/api/src/api/roadmap/verify.py` | The postponed-first rule |
| `apps/api/src/api/engine.py` | `promised(db, uid)` query, added to `engine_profile` |
| `apps/api/src/api/proactive.py` | `welcome_back` trigger, placed before `goal`/`missed` in the trigger order |
| `apps/web/src/...` (Today, Plan, Journey) | Restart banner line and the "Was due" tag. Copy only, no new page. |

## Tests

New `apps/api/tests/test_restart_postponed.py`. It uses the engine with no database:

1. 8 quiet days, then today → the next 3 days have 60% goal minutes, and semester minutes are unchanged.
2. Same log, rebuilt the day after the student comes back → the window still ends on R+2. It doesn't move.
3. 6 quiet days → no ramp. A 10-day declared break → no ramp.
4. Ramp makes the plan not fit → the ramp is dropped and `restart.reason` says so.
5. Two missed modules and one new one → missed ones come first, oldest promise first, and prerequisites still come before.
6. A postponed module that has since been finished or claimed → no longer postponed.
7. `verify` rejects a hand-made plan that puts new work before postponed work.

## Out of scope here

- Dropped COULD work coming back when there's room. That's already handled as "restored" by compress.
- The weekly per-cause fixes and the 7-day re-check (B · Week). They're a separate plan.
- A ramp after a declared break. We can add it later as a setting if students ask for it.
