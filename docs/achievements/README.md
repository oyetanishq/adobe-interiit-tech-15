# Achievements: what a student unlocks, and how they use it

**Built** (phases 1 to 4; see section 6). The `Madhavan` branch (checked out in `template/achivement-demo/`, head `d93e331`, "streak rewards")
already has a working achievement system, but it was cut from an older base and never merged. `main` has the
streak it needs (`GET /api/dashboard` → `streak`, `celebrated`) and an empty **Achievements** tab on the Mastery
page (`apps/web/src/pages/mastery/index.tsx`, "Coming soon."). This page says what the demo has, how a student
unlocks and uses each reward, and how to bring it to `main` in phases.

[showcase.html](showcase.html) shows the full collection for a sample student: what is unlocked, what is locked,
and what each item does once it is equipped. Open it in a browser. The art it uses is copied into [art/](art/).

## 1. What the demo has

There are two separate systems in the demo. Both keep their state in `localStorage` only.

| System | Unlocked by | Files on `Madhavan` |
| --- | --- | --- |
| **Streak Rewards**: milestones, EXP, a shop, buddy cosmetics | the learning streak | `apps/web/src/lib/streak-rewards.ts` (rules), `lib/use-streak-rewards.ts` (storage hook), `pages/home/streak-rewards.tsx` (the dialog), `components/fork/rewarded-buddy.tsx` (buddy with scarf / spark), `styles/streak-rewards.css`, `public/fork/streak-rewards/*.webp`, `tests/streak-rewards.test.ts` |
| **Skill achievements**: a trophy shelf | skills demonstrated | `lib/skill-mastery/progress.ts` (`achievementsFor`), `pages/skill-mastery/achievements.tsx` |

Reward state is stored under `fork:streak-rewards:v1:<userId>` and the trophy shelf under the page's `recordKey`.
So both are per device. Clearing the browser loses everything, and a second device starts at zero.

## 2. How a student unlocks rewards

### 2.1 Streak milestones (collectibles)

A **learning day** is what the server already counts in `dashboard._learning_days`: a finished task or a score
(`learner_events`), a weekly check or a finished assessment set on that date. A grace day or a repaired day keeps
the run going.

The demo keeps `best`, the longest run it has seen. It is the largest of: its stored `best`, today's run, and any
milestone the dashboard has already celebrated. `best` only goes up, so a broken streak never takes a reward back.

| Day | Reward | EXP bonus | What it is | Use |
| --- | --- | --- | --- | --- |
| 10 | **Golden Lotus** | +1,000 | gold-paper collectible | kept in the collection |
| 21 | **Sky Scarf** | +1,500 | folded blue scarf | **equip**: the buddy wears it on Home, My Buddy and in the rewards preview |
| 45 | **Foxie the Crystal Fox** | +2,500 | ice-blue origami fox | kept in the collection |
| 90 | **Victory Spark** | +4,000 | cheerful expression and greeting | **equip**: the buddy uses its celebrating pose with a spark, and plays a greeting |
| 150 | **Fenix the Paper Phoenix** | +6,000 | paper phoenix | kept in the collection |

### 2.2 EXP

EXP is worked out every time from the state, never stored as a balance:

```text
balance = 100 × (learning days recorded)  +  sum of milestone bonuses with day ≤ best  −  sum spent in the shop
```

Each learning day counts once (they are kept as a set of dates). A 45-day streak with 45 recorded days gives
4,500 + 1,000 + 1,500 + 2,500 = 9,500 EXP.

### 2.3 The EXP shop

| Item | Price | Limit | Use |
| --- | --- | --- | --- |
| **Streak Shield** | 1,200 | any number | covers one missed day that could be saved (see below). The day shows as a shield in the week strip and the run counts across it |
| **Prism ID Frame** | 2,500 | once | **equip**: a pearlescent frame around the profile photo (Profile page) |
| **Otto the Otter** | 5,000 | once | a sixth buddy: Otto appears in the buddy picker on Profile; picking him equips him |

A shield can only cover a day in the last seven that is not already active, where either the server marks it as
eligible for grace or repair, or the day before it was active (and, if it is older than yesterday, the student
has learned since). `shieldTarget` finds that day; `applyStreakShield` uses one shield on it. If the server later
covers the same day with grace or repair, the shield is given back.

### 2.4 Skill achievements (trophy shelf)

Unlocked by the number of skills the student has **demonstrated**, counted per track. Each has a target; the shelf
shows the three most recent, the "next milestone" with a progress bar, and the rest as earned / in progress /
locked. A newly earned trophy plays an origami "unfold" the first time it is seen.

| Track | Achievements (target) |
| --- | --- |
| all | First steps (1 skill), Deep dive (a level 3 or 4 skill), Connected knowledge (skills in 4 domains) |
| SDE | Builder's toolkit (Git, shell, debugging: 3), Algorithmic mind (5 DSA), Programming foundations (5), Systems thinker (3 OS), Across the stack (web + systems/DB: 2) |
| AI/ML | Quantitative foundations (3 maths), Data toolkit (3 Python & data), Model builder (4 classical ML), Neural workshop (3 deep learning), From data to production (3 domains) |

## 3. Where the student sees and uses them

| Place | What it shows | Action |
| --- | --- | --- |
| Home → streak popover | "Streak Rewards · N EXP available" link with the lotus | opens the rewards dialog |
| Rewards dialog → **Milestones** | the next milestone (art, days to go, progress bar) and the trail of all five | none, it is a view |
| Rewards dialog → **Collection** | earned milestones and bought items, plus a buddy preview | **Equip / Remove** for scarf, spark, frame, Otto; **Play greeting** when the spark is on |
| Rewards dialog → **EXP Shop** | the three items, price, EXP still needed | **Redeem**; **Use shield** on the day it can cover |
| Home hero, My Buddy page | `RewardedBuddy`: the buddy with the scarf and / or spark | none |
| Profile → photo | the Prism ID Frame when equipped | |
| Profile → buddy picker | Otto, once bought | pick him |
| Mastery → Achievements | the skill trophy shelf | tap a trophy to replay its reveal |

## 4. Bringing it to `main`

### 4.1 What fits as it is

`main`'s `Streak` type and `celebrated` list are the same shape as on `Madhavan` (checked: `diff` of
`export interface Streak` in `apps/web/src/lib/dashboard.ts` is empty), so `streak-rewards.ts` and its tests work on
`main` unchanged. The skill icons the trophy shelf uses are already in `main` under `public/fork/growth/icons/`.

### 4.2 What has to change

| # | Problem in the demo | Change |
| --- | --- | --- |
| P1 | Everything is per device (`localStorage`) | keep reward state on the server, in `dashboard_state.data.rewards` (written with `_patch_state` in `routes/dashboard.py`, which sets one key with `jsonb ||`, so it never overwrites another writer's part) |
| P2 | Learning days are credited only when the student opens Home and only from this week's strip, so days learned while away from Home are never paid | the server already has every learning day (`_learning_days`): count EXP from that set, and work out `best` from the full history, not just the current run |
| P3 | Shields live outside the streak, so the server's run, the bell and the buddy don't see them | add a `shields` map to `dashboard_state` next to `grace` and `repairs`, and let `_streak` treat a shielded day like a repaired one. Then `protectedStreak` in the web is no longer needed |
| P4 | Milestones celebrated on Home are 3, 7, 14, 30, 60, 100; rewards are at 10, 21, 45, 90, 150 | keep both lists but show the next reward inside the milestone celebration ("4 more days to the Golden Lotus") so the two don't feel unrelated |
| P5 | Skill achievements count "demonstrated" skills from the demo's own catalogue (`skill.domain`, `skill.level`), which `main` doesn't have | re-define them on `main`'s `GET /api/me/mastery` (`MasteryView`), see 4.3 |
| P6 | The buy is a client edit, so anyone can grant themselves items from DevTools | buys, equips and shields go through `POST /api/rewards/*`, which re-checks the balance and the rules |

### 4.3 Skill achievements on `main`

`main` has `status: "mastered"`, `importance`, `topics_mastered` per skill, `ready` and `confidence` for the goal.
The same art and names map onto those:

| Id | Title | Art | Criterion on `MasteryView` | Target |
| --- | --- | --- | --- | --- |
| `first` | First steps | first | topics mastered, summed over skills | 1 |
| `depth` | Deep dive | inquiry | skills with `status = "mastered"` | 1 |
| `breadth` | Connected knowledge | branch | skills with at least one mastered topic | 4 |
| `must` | Core covered | mastery | `MUST` skills mastered / all `MUST` skills | all |
| `toolkit` | Builder's toolkit | prototype | skills mastered | 5 |
| `judge` | Sharp judgement | computation | `confidence.right` when `confidence.certain ≥ 20`, as a share | 80% |
| `recheck` | Kept it fresh | materials | at least one skill mastered, `counts.rechecks_due = 0` and no skill in `refresh` | 1 |
| `ready` | Goal ready | transfer | `ready.passed / ready.total` | all |

These are worked out on read (as the rest of Mastery is), so a reset or an admin edit
(`docs/data-control/README.md`) changes them at once. Unlike streak milestones, they can be lost if the evidence
goes away. The shelf says "Earned on <date>" from a `first_earned` map stored next to the rewards, so the history is
kept even if the current state drops below the target.

### 4.4 Phases

1. **Port the UI as it is.** Copy the files in section 1 onto `main`, add the Streak Rewards link to the streak
   popover in `pages/home/index.tsx`, `RewardedBuddy` on Home and My Buddy, the frame and Otto on Profile. Add
   `otter` to `Animal` in `lib/buddy.ts`. Run `tests/streak-rewards.test.ts`. Still device-only, but shown in a
   day.
2. **Server-side wallet (P1, P2, P6).** `GET /api/rewards` returns `{ best, learned_days, balance, redeemed,
   equipped, shields }`; `POST /api/rewards/redeem`, `/equip`, `/shield`. Move the rules in `streak-rewards.ts`
   into `apps/api/src/api/rewards.py` with a pytest copy of the three node tests. On first load, a non-empty
   `localStorage` wallet is offered once for import (equips and buys only; EXP is always recomputed).
3. **Shields in the streak (P3).** `_streak` reads `data["shields"]`; the week strip gets the `shield` state from
   the server.
4. **Mastery → Achievements tab (P5).** Replace "Coming soon." with `achievements.tsx`, fed by the table in 4.3.
5. **Celebrate (P4).** On a milestone or a new trophy, the bell gets a card and the buddy mentions it once in chat.
   Neither does this today: the only streak celebration on `main` is the pulse on the Home streak button.

### 4.5 Tests

| Test | Checks |
| --- | --- |
| `tests/streak-rewards.test.ts` (exists) | each day paid once, past milestones kept after a reset, a cosmetic bought once, equip only what is owned, one shield on one eligible day, the shield given back when the server covers the day |
| `apps/api/tests/test_rewards.py` (new) | the same rules on the server; a redeem with too little EXP is refused; two parallel redeems spend once |
| `apps/web/tests/achievements.test.ts` (new) | the table in 4.3 on a fixed `MasteryView` |

## 5. Not in scope

- Leaderboards or comparing EXP between students. Rewards are personal, on purpose: the streak and EXP motivate
  the student without ranking them.
- Paying EXP for anything that affects learning (skipping a check, unlocking a topic early). The shop only sells
  cosmetics and the shield, which protects a run the student already earned.

## 6. What was built

Phases 1 to 4 are on `main`. Phase 5 (a bell card and a chat mention for a new milestone or trophy) is not.

| Part | Where |
| --- | --- |
| The rules: milestones, EXP, the shop, wearing, shields, trophies | `apps/api/src/api/rewards.py` |
| The routes: `GET /api/me/rewards`, `POST /redeem`, `/equip`, `/shield`, `GET /trophies` | `apps/api/src/api/routes/rewards.py` |
| Shielded days in the streak (`state: "shield"`) | `routes/dashboard._streak`, `dashboard_state.shields` |
| Otto's name in the buddy's own messages | `proactive._buddy_name` |
| The wallet every page reads, loaded by the app shell | `apps/web/src/lib/rewards.ts`, `layouts/app-layout.tsx` |
| The Streak Rewards dialog, opened from the streak popover (or `/?rewards=1`) | `apps/web/src/pages/home/streak-rewards.tsx` |
| The buddy wearing the scarf and the spark (Home hero, My Buddy) | `components/fork/rewarded-buddy.tsx` |
| Otto in the picker, the frame on the photo | `pages/profile/index.tsx`, `lib/buddy.ts`, `lib/use-my-buddy.ts` |
| Mastery → Achievements | `pages/mastery/achievements.tsx`, `styles/mastery.css` |
| Art | `apps/web/public/fork/streak-rewards/` |
| Tests | `apps/api/tests/test_rewards.py` (the rules without a database, the routes with one) |

Where it differs from the plan:

- **No `localStorage` import.** Nothing on `main` ever wrote the demo's local wallet, so there is nothing to import.
- **`best` is not stored.** It is the longest run in the whole learning history (grace, repaired and shielded days
  count), worked out on every read. A broken streak still never takes a reward back, because the old run is still on
  record. Only an admin removing the evidence can lower it, and then what was worn but is no longer owned is shown
  as not worn.
- **A shield is not given back** if grace or a repair later covers the same day: a shielded day is active, so grace
  and repair can no longer pick it.
- **A shield can start on a longer gap.** The demo (and a repair) only offers a missed day that closes the gap on its
  own. With two or more days missed in a row up to yesterday, that left a student holding shields with no day to use
  them on. `rewards.shield_plan` offers the first day of the gap when the student's shields, an unused grace day (for
  a day this week) and an unused repair can cover all of it; once it is covered, the next day is a single missed day
  as usual. When nothing can be covered, the dialog says why (no gap, a gap longer than they can cover, or more than
  a week back).
- **The trophies are worked out on the server** (`rewards.trophies`, from `mastery.mastery`), not in the web, so the
  table in 4.3 is tested in `test_rewards.py` and there is no `achievements.test.ts`.
- **Otto is worn, not chosen.** `users.buddy` keeps the animal the student picked (its check constraint is
  unchanged). Wearing Otto shows him everywhere the student's buddy appears; picking another animal takes him off.
- The milestone toast on Home (3, 7, 14, 30, 60, 100) is unchanged (P4 not done).

### 6.1 The seed students

`apps/api/scripts/seed_rewards.py` gives eight of the 20 onboarded seed students something to show, through
`api.rewards`' own rules (nobody spends EXP they don't have or wears what they don't own). It writes `rewards` and
`shields` into `data/seed/public/dashboard_state.csv`. For three students it also adds a few practice-quiz `score`
rows to `learner_events.csv`, filling gaps in their history so a long enough run reaches the Sky Scarf. `score` rows
count as learning days but mastery doesn't read them, so nobody's mastery changes.

| Student | Best streak | Shows |
|---|---|---|
| 2 Tanvi | 37 | Golden Lotus, Sky Scarf; bought and wears Otto the Otter |
| 3 Arnav | 25 | Golden Lotus, Sky Scarf (worn); one shield used |
| 7 Lavanya | 21 | Golden Lotus, Sky Scarf and Prism ID Frame, both worn; one shield used |
| 13 Siddharth | 13 | Golden Lotus; one shield used; a frame he doesn't wear |
| 4 Riya | 6 | wears a Prism ID Frame |
| 11 Fatima | 9 | one shield used |
| 1 Nikhil, 15 Sneha | 7, 3 | a spare shield each |

Nobody reaches Crystal Fox (45 days) or beyond: the seed's history is only six weeks long. Trophies aren't seeded:
they are worked out from mastery, and their first-earned date is stamped the first time a student opens Mastery.
Running the script again changes nothing. A database picks this up on `uv run python -m api.seed --reset`.
