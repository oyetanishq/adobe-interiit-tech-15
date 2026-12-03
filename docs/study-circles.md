# Study Circles — the plan

A **study circle** is a small group (3 to 8 students) from the same college who help each other.
This page replaces the "coming soon" page at `/study-circles`, and the sidebar loses its "Soon" tag.
It has its own look, not the template's: the app's shell, fonts and colours, with a **seat ring** as its mark (members sit around a circle; free seats are dashed, seats held by an invite are dotted). Each circle gets one of six soft accent colours.

## What changes from the template

| Template part | Decision |
|---|---|
| Skill Exchange | **Keep.** Skills now come from the mastery model. |
| Study Together | **Built:** scheduled group video calls (see [circle-video-calls](circle-video-calls/README.md)). |
| Circle Library | **Keep, links only.** No file uploads (we have no S3). |
| Doubt Board | **Merged into one live Circle Feed.** |
| Shared Commitments | **Removed.** |
| Weekly Reflection | **Removed.** |
| Join via invite / Create | **Keep, and add Discover.** Invites go to a person, not a code. |

So a circle has four parts: **Feed**, **Skill Exchange**, **Library** and **Study Together**.

## 1. Finding a circle

- Every circle is **Open** or **Private**. The owner picks one and can change it later.
- **Discover** lists Open circles with free seats. The best matches come first:
  - the circle's goal is close to yours (academic, career or both), and
  - its members can help with what you need, or need what you can help with.
- On an Open circle you press **Ask to join** and can add a short note. The owner accepts or declines.
- A Private circle never shows in Discover. The owner **invites a student by name** (searching the college). The invite shows on that student's Study Circles page and holds a seat for 7 days.
- Seats count invites that are still waiting, so a circle never goes over its size.
- **Block** and **Report** stay from the template. A blocked person's posts are hidden, and they never show up in your Discover.

## 2. Skill Exchange

- **Can help with** = goal topics the mastery model says you have *Mastered* (or *Needs refresh*), and core or option courses you got an A*, A or A- in.
- **Needs help with** = goal topics you are *Learning* or *Stuck* on, and courses you failed and haven't cleared yet.
- Topics, not whole skills: a whole skill is rarely mastered early on, so skill-level lists would stay empty.
- You can **add or hide** any item. We store only your changes, so the mastery-based list keeps updating by itself.
- The tab pairs people inside the circle: "Riya can help you with Heat Transfer; you can help her with Python."
- The same lists drive the Discover ranking.
- **Shared and related topics (4 Dec 2026, docs/shared-skills.md).** Python basics and SQL querying are one topic
  for every domain, so an AI-ML student strong in SQL and an SDE student stuck on it now match. Topics from the
  student's other goals count too. A member who knows a topic *related* to one you need (for example Python basics
  and Chemical's Python for engineering) is a weaker match: it scores 1 instead of 3 in Discover ("Asha knows
  Python basics, close to Python for engineering"), and the pair card lists it apart (`they_know_close`).

## 3. Circle Feed (chat and doubts in one place)

- One feed per circle, with the newest at the bottom, like a chat.
- Any message can be **marked as a doubt**, either when you send it or later by its author.
- A doubt shows as a card and gets its own **reply thread**. Replies don't fill up the main feed.
- A doubt can be **marked solved** by the person who asked it or by the owner. You can filter the feed: All · Open doubts · Solved.
- **No Buddy here.** Buddy is for general help and never answers subject doubts. Only peers answer.
- **Live updates:** a websocket pushes new messages, replies and "solved" changes to everyone who has the circle open.
  - You still send a message with a normal API call. The websocket only tells others about it.
  - The API publishes each change on Redis (one channel per circle). Every API process passes it on to its open sockets, so this works with more than one server process.
  - The socket checks your login cookie and your membership, like every other API call.
  - After a reconnect, the page asks for "everything since the last message I saw", so nothing is missed.

## 4. Circle Library

- Members add a **link** (Drive, GitHub, a YouTube video…), a title, a kind (Notes, Past questions, Revision sheet, Project reference, Video, Other), and a short note.
- Only `http`/`https` links are allowed. A link is removed by its author or by the owner.
- File uploads can come later, behind one storage module, if we get S3.

## 5. Study Together

Members plan call sessions; they show in everyone's calendar, and from 10 minutes before the start members join a video call (our own LiveKit server) with chat, screen share, optional in-browser captions and a summary afterwards. The full design: [`docs/circle-video-calls/README.md`](circle-video-calls/README.md).

## Data (new tables, one migration)

`circles` (name, goal, size 3–8, open/private, owner) · `circle_members` · `circle_join_requests` · `circle_invites` · `circle_posts` (message or doubt, solved time, parent for replies, topic) · `circle_links` · `circle_skill_overrides` (added/hidden skills per student) · `circle_blocks` · `circle_reports`.

Leaving a circle hands it to the longest-standing member. The last member to leave deletes the circle.

## Sample data (dev only)

A separate script, `apps/api/scripts/seed_circles.py`, **not a migration**, so it never runs anywhere else:
- It puts the 6 seeded students into 4 sample circles (3 Open, 1 Private), with feed messages, doubts with replies, and links. Diya is in one of them and has an invite to the private one, so logging in as Diya shows every part.
- It adds a few "can help with" items for the seeded students, because nobody has mastered a topic yet.
- It can be run again safely, and `--remove` removes exactly what it added.

For a fuller demo, `apps/api/scripts/seed_journeys.py` (also dev only, not a migration) resets all 11 seeded
students and gives each two weeks of use: a goal, a roadmap, done and skipped activities, module checks with
written and hands-on answers, weekly checks, check-ins, calendar items and buddy chats. It also adds four
goal-matched circles with doubts, links, "can help with" items, one past video call (transcript and summary) and
one coming up. Each student leaves the `seed_circles.py` circles when reset, so use one script or the other.
`--remove` resets the students and removes its circles. See the script's docstring for the details.

## Decisions I made (overturn any)

- Replies go **one level deep** (no replies to replies).
- Only the asker or the owner can mark a doubt solved.
- Discover shows **circles, not single people**. You can't message a stranger directly. This keeps it safe and simple.
- A student can be in at most **6 circles** at once.
- **Hide** (block) is per person and silent: their posts and links disappear for you, and they never see your circles in Discover. **Report** is stored for the admins (there is no admin screen for reports yet).
- Circle size is 3–8 (raised from the template's 6 on 2026-11-30). Bigger groups (a class, a club) would be a different feature, not a bigger circle.
- The websocket pushes changes only. It is never the way messages are sent.

## Not in this version

Topic tags on doubts and links (removed on 2026-11-30 to keep posting simple; the API still accepts an optional `topic`).


Video calls, scheduled sessions, file uploads, direct messages, notifications outside the page.
