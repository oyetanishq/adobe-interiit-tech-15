# One clock: the app runs on the real date

## In short

The app used to have two clocks: the whole app pinned to 4 Aug 2025 (`APP_TODAY`, because the only academic calendar
was 2025-26), and a per-student "Demo clock" on the Dashboard to jump days ahead. Both are gone. Every student's
today is the real date.

## Decisions (2 Dec 2026)

1. **Real date everywhere.** `APP_TODAY` is no longer set by compose, `.env` or the deploy. It still exists for one
   reason: the tests pin a date inside their own test calendar (`apps/api/tests/conftest.py`).
2. **No Demo clock.** The Dashboard box, `POST /me/clock` and `/me/clock/reset` are removed, and migration 0034 drops
   `learner_settings.clock_offset_days`. Tests that need days to pass move the app's date in the test itself.
3. **A drafted 2026-27 calendar.** `data/seed/roadmap/calendar.json` now also has:
   - `2026-odd`: the 2025 odd term moved 52 weeks (teaching 17 Jul – 5 Nov 2026, end-sems 9 – 24 Nov 2026);
   - `2026-even`: registration 25 Nov 2026 – 7 Jan 2027 (so Semester Planning is open during the break), teaching
     8 Jan – 10 May 2027, mid-sems 1 – 5 Mar, recess 22 – 26 Mar, end-sems 12 – 28 May 2027.
   It is marked ASSUMED, so the buddy says to confirm dates with the academic office. Replace them with the real
   2026-27 calendar when it is available. The seed students (admitted 2024, semester 5) line up: semester 5 just
   ended, semester 6 starts in January.
4. **Old roadmaps rebuilt.** Roadmaps saved on the demo date started in Aug 2025. `scripts/move_to_real_date.py`
   rebuilds each from today and moves a target date already in the past forward by the same gap. Answers, mastery and
   settings stay. Done on the dev database (2 Dec 2026). The deployed app needs nothing: its database lives inside the
   Cloud Run service and starts fresh at every deploy, so every roadmap there is built from today.

## For the deployed app

1. Delete the old `APP_TODAY` variable in the GitHub repository's Actions variables (nothing reads it any more).
2. `deploy/cloudrun/upload-data.sh` (the new calendar), then run the deploy workflow.
