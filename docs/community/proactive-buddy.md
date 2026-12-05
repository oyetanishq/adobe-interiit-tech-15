# Proactive buddy

The buddy stops waiting to be asked. It notices things and speaks first, through the bell (top right). It can tell you something, ask you a question, or suggest a change to your plan.

## In one picture

```
 every 15 min (server loop)
        │
        ▼
 ┌──────────────┐   signals we already have:      ┌──────────────┐
 │  Triggers    │◄── missed work, rechecks due,   │  Limits      │
 │  (plain code)│    stuck topics, mood check-ins,│  quiet hours │
 └──────┬───────┘    goal readiness, mastery,     │  daily cap   │
        │            calendar items               │  no repeats  │
        ▼                                         └──────┬───────┘
  candidates ──────────────────────────────────────────►│
                                                         ▼
                                           ┌─────────────────────────┐
                                           │ AI writes the message   │
                                           │ (trigger + memory +     │
                                           │  learner state)         │
                                           └────────────┬────────────┘
                                                        ▼
                                        buddy_notifications  ──►  the bell
                                                                    │
                          reply (chip or chat) ──► chat session ──► memory learns
```

## Decisions

| # | Decision | Why |
|---|----------|-----|
| 1 | **Code decides *when*, the AI decides *what to say*.** | Plain rules are predictable and cheap. The AI is only called when there's a real reason to speak. |
| 2 | **A background loop on the API checks every 15 minutes.** It starts with the app. A Postgres advisory lock means only one copy runs at a time. | You chose this, so notifications are already waiting when the student opens the app. No new service. |
| 3 | **Only students active in the last 14 days are checked.** | Keeps the loop light, and nobody gets messages they will never see. |
| 4 | **Three kinds: nudge, question, suggestion.** | A nudge just tells you something. A question waits for your answer. A suggestion carries an Accept / Decline preview card. |
| 5 | **Suggestions reuse the existing proposals flow.** | The plan only changes when the student taps Accept, the same as with chat previews. The memory profile already says "ask before irreversible actions." |
| 6 | **Questions get one-tap chips plus "Reply in chat".** Both answers are written into a chat session. | The existing memory step then learns from the reply, so we don't need a second memory path. |
| 7 | **The student picks Quiet / Normal / Chatty on Profile** (1 / 3 / 5 a day). Normal is the default. | You chose this. Calendar reminders don't count toward the cap: they are the student's own items. |
| 8 | **Nothing during sleep hours.** These come from the routine the calendar already stores. Anything due then waits until wake time. | A buddy that pings at 1 a.m. feels like spam. |
| 9 | **One new message per check, at least 2 hours apart** (reminders excepted). | Messages arrive one at a time, not in a burst. |
| 10 | **No repeats.** Each trigger has a key (e.g. `recheck:recursion:2026-11-29`). The same key never fires twice, and a dismissed kind of trigger rests for 3 days. | Stops nagging. |
| 11 | **If the AI is off or fails, a short fixed message is used instead.** | The bell still works in demos without an API key. |

## v1 triggers

Every signal below is computed somewhere today. The triggers only read it.

| Trigger | Fires when | Kind | Example |
|---|---|---|---|
| Missed work | Yesterday's planned work isn't done (`tools.get_progress`) | suggestion | "Arrays practice slipped yesterday. Move it to tonight?" → *replan preview* |
| Recheck due | A mastered topic's 7-day recheck is due (`gap.recheck_due`) | nudge | "Quick 3-question recheck on recursion, about 5 minutes." |
| Stuck | A topic is in `gap.stuck` | question | "DP has been tough. Want an easier warm-up first?" [Yes] [I'm fine] |
| Low mood | The last check-in said *draining* or *difficult* | question | "Yesterday felt heavy. Lighter day today?" [Yes, lighter] [Keep going] |
| Goal at risk | The finish date passes the target date, or readiness drops | suggestion | "At this pace you finish 9 days late. Want to see options?" |
| Win | A skill becomes mastered, or the goal becomes ready | nudge | "You mastered Graphs! 🎉" |
| Calendar | An event or task starts within 30 minutes | nudge (fixed text) | "Mock interview in 30 min." |

Priority when several fire: calendar > goal at risk > missed work > low mood > stuck > recheck > win. The highest ones are sent until the cap is reached.

## What gets built

**API**
- Migration `0023_buddy_notifications`, schema only:
  - a new table `buddy_notifications`: id, user_id, kind, trigger_key (unique per user), body, chips (jsonb), proposal_id (nullable), status (`unread` / `read` / `answered` / `dismissed`), created_at;
  - new columns `learner_settings.buddy_voice` (`quiet` / `normal` / `chatty`, default `normal`) and `last_seen_at` (set when the bell checks in).
- `proactive.py`: the triggers, the limits, and the message writer.
- The loop, started from `main.py`'s lifespan. `BUDDY_LOOP=false` turns it off.
- Routes:
  - `GET /notifications` lists them;
  - `POST /notifications/{id}/read`, `/dismiss`, and `/answer` (a chip);
  - `POST /notifications/{id}/chat` opens chat with the buddy's question already there;
  - `PUT /notifications/voice` sets Quiet / Normal / Chatty;
  - `POST /notifications/check` runs the checks for you now (for demos, after a clock jump). It skips the 2-hour gap but keeps every other limit.

**Web**
- `NotificationBell` lists the real notifications: an unread dot, the buddy's face, chips, Accept / Decline for suggestions, and "Reply in chat". It checks for new ones every minute while the app is open.
- A Quiet / Normal / Chatty setting on Profile.

**Not in v1**: browser push notifications (when the app is closed), email, and per-student time zones (the server clock is used, plus the existing demo clock offset).

## Open for you to overturn

These were my calls, not yours:
- the 15-minute interval and the 14-day "active" window;
- the trigger priority order;
- the 3-day rest after a dismiss;
- the caps (1 / 3 / 5 a day);
- the 30-minute reminder lead time;
- the 2-hour gap between messages;
- one-tap answers saved to memory as a two-line conversation ("Clear buddy memory" on Profile also clears the bell).
