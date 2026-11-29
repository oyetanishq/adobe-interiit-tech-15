# Plan: the FORK redesign

The student app moves to the design in `template/index.html`: a calmer look, a new name (**FORK**), a buddy character on every screen and a longer onboarding. This plan says what changes, in what order, and what each phase needs from the backend.

## Decisions already made

| Question | Decision |
| --- | --- |
| Name | **FORK in the UI only.** Logo, page titles and copy say FORK. Code, folders, compose project, images and database names stay "learning-buddy", so nothing breaks. |
| Pages with no backend yet | **Real data first.** The early phases restyle what already works and add Calendar and Acads from data we already have. Project Studio, Study Circles, Interview Studio and the origami islands come last, each with a real backend. Nothing ships with fake data. |
| Onboarding directions | **Our 3 goals:** Entry-level SDE, Backend SDE and Chemical core graduate trainee, shown with the template's card layout. More directions arrive as `data/seed/roadmap/goals.json` grows. |
| Practice and Playground | **Practice opens from where you are** (changed 2026-11-29, when Learn was dropped): a topic's quiz and its hands-on tasks open from the dashboard, My Journey and My Growth, restyled as the template's "Active practice". **Playground** stays as its own sidebar item. The Practice list and topic pages go away. |
| Art | **The template's 151 illustrations are ours.** They are extracted into `apps/web/public/fork/` as `.webp` files (about 9 MB), in git. |
| Look | **Both looks, as designed.** Onboarding is warm cream and sage with watercolour lake scenes ("calm waters"). The app is cool grey and white with soft blue gradients. One shared set of fonts, buttons, cards and spacing underneath. |
| Journey | **The template's origami islands on the live roadmap** (changed 2026-11-29): each island a skill, each stop a topic, the topic's modules in its details. Only roadmap work, without the semester courses. |
| Admin | A simple restyle in the last phase: the same components, no buddy or illustrations. |

## What the template contains

It's a single-file concept: 17 onboarding screens and 18 app screens, switched by hash routes (`#welcome`, `#today`, …), all with sample data.

### Onboarding (calm-waters look, a progress bar with 5 phases: Arrive · Meet your buddy · Find direction · Shape your path · Begin)

| Template screen | What it does | Ours today |
| --- | --- | --- |
| `welcome` | Lake scene, "Find your way, at your own pace", continue with college email or a demo profile | Login page |
| `identity` | **Learner card** (name, college, programme, semester, CPI; "Edit details") and **choose your companion** (6 buddies) | Academic record step (no buddy) |
| `goals` | Pick a direction (8 cards), "Compare two directions", "Enter my own goal" | Goal step (3 goals) |
| `domain-detail` | What the direction leads to, plus a 15-minute first experiment | none |
| `career-compare` | Two directions side by side, with shared foundations | none |
| `diagnostic-intro` | Overall level: Beginner / Intermediate / Advanced | Self-rating step |
| `skills-setup` | **Per-skill confidence sliders**, with the buddy as the slider handle (Not explored → Can teach others; "Not sure") | none (one global rating) |
| `check-intro`, `diagnostic`, `check-done` | A short skill check: "I'm not sure yet", "Finish later" | Diagnostic step |
| `results` | Starting point and the next milestones | Result step |
| `preferences` | Learning formats (videos, docs, blogs, repos, interactive) | none |
| `practice-setup` | Practice types (coding problems, debugging, projects, timed challenges, …), plus hints and difficulty | none |
| `week-setup` | Hours per week (3/5/7/10), spread across the week, minutes per day, "Edit days & commitments" | Hours step + date step |
| `plan-build` | An animated "building your plan" checklist | Plan preview |
| `first-week`, `first-action` | A provisional first week, why this plan, one first step | none |

### App (cool look; sidebar sections Your space · Academics · Beyond classes; notification bell; a floating **Ask your buddy** button on every page)

| Template screen | What it shows | Our source |
| --- | --- | --- |
| **Dashboard** (`today`) | Greeting, **next best step** hero with the buddy, today's plan, this week, weekly learning check, evening check-in, "What got in the way?" | `/api/me/today`, `/plan`, the mastery quiz, plus new check-ins |
| **My Journey** | Origami islands with a path of stops, pan and zoom, "Continue learning" | `/api/me/plan/map` through `<JourneyMap>` (Phase 3) |
| **My Buddy** | Full-page chat with the buddy, suggested prompts, "What I'm using right now", History, Settings | The chat drawer, moved to a page |
| **My Growth** | Skills Atlas (skill branches with progress), Achievements, Portfolio, **Compare two career paths** | `/api/me/mastery`, graded attempts |
| **Interview Studio** | Practice Room, Interview Room and Simulation Room; competencies | Later phase |
| Milestone, **Learn** (Watch · Read · Practice), Complete | One stop of the journey as a short lesson, then a celebration | Dropped 2026-11-29. Its "Active practice" and "Lesson complete" looks dress the quiz page |
| **Acads** | This semester's courses, relevant electives, credit transfer (NPTEL), minors | `student_courses`, `courses.csv`, `course_topics.csv`; tabs, no credit transfer (Phase 5) |
| **Semester Planning**, Elective explorer, Course details | Credit plan, timetable, shortlist, course pages | Left out for now (2026-11-29) |
| **Calendar** | Day/Week/Month; classes, sleep, practice sessions, tasks, events | Roadmap sessions + class slots + new events |
| **Project Studio**, **Study Circles** | Projects, professors, internships; small peer groups | Later phase |
| Profile & settings | Learner details, "Make FORK work for you", calm-waters settings, skill evidence | `/api/me/profile` + new preferences |

### The buddy

- **Six companions:** Bibo (rabbit), Finn (fox), Milo (dragon), **Pip (penguin, default)**, Ollie (owl) and Miso (cat).
- **Two art sets:**
  - *calm-waters* poses for onboarding: attentive, waving, reflective, determined, …
  - *mascots* poses for the app: idle, welcoming, curious, thinking, reading, focused, explaining, encouraging, celebrating, exploring, planning.
- **Pose fallback:** when an animal doesn't have a pose, the template maps it to the nearest one. We keep that mapping.
- **The choice is saved on the server**, not in localStorage, and can be changed in My Buddy → Settings and in Profile.
- **The buddy is the chat assistant.** The chat's system prompt gets the buddy's name and personality line, e.g. "Pip: bright and determined, cheers you on".

### Visual system

The template's last stylesheet overrides its first, and the final values are what it actually shows:

- **Font:** the template's own stack, `Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`. The template never loads Inter, so it actually renders in the system font (San Francisco on a Mac, Segoe UI on Windows), and so do we. There's no serif in the final design. Headings are weight 540 with -0.048em letter-spacing.
- **App colours:**
  - white page and cards;
  - ink `#202123`, deep `#333641` (navigation), muted `#666970`;
  - lines `#e3e3e6`, hover `#ededf0`, soft cards `#f4f4f7`, sidebar `#f7f7f8`;
  - hero cards wash from `#eef1f8` to `#b9dcf7`.
- **Calm-waters colours (onboarding):**
  - paper `#faf9f6`, forest `#243b35` (primary buttons), sage `#8ca89b`;
  - water `#e7ede8`, lines `#d7ded5`, focus `#547c6c`.
- **Components:** cards with 17 px corners, pill buttons (dark, outlined, ghost), chips, a sidebar with section labels, the phase progress bar, toasts and dialogs.

They live in `apps/web/src/global.css` (the `fork-*` and `calm-*` tokens and the `fork-display` and `fork-hero` utilities), `lib/fork-styles.ts`, `components/fork/` and `layouts/onboarding-shell.tsx`. **`/design` shows all of them**, every buddy in every pose, and a sample onboarding screen (`/design/onboarding`).

## Phases

Each phase ships on its own branch and leaves the app working. Old pages are removed only when their replacement lands.

### Phase 0: foundations

**Status: done (2026-11-28).** Pictures keep the template's own paths under `apps/web/public/fork/` (`calm-waters/`, `mascots/`, `journey/`, `growth/`), so the pose names match its code.

- **Assets:** extract the 151 `.webp` files into `apps/web/public/fork/` (`buddies/`, `mascots/`, `scenes/`, `journey/`, `growth/`), with a small script, kept in `template/`, that does it again if the template changes.
- **Design system:** new tokens and Tailwind theme, the self-hosted fonts, and the shared components (Button, Card, Chip, Field, Dialog, Toast, ProgressBar, PageHeader).
  - The old map-poster `lib/styles.ts` stays until its last page is gone.
- **`<Buddy pose animal />` component:** the pose fallback map, sizes, and a speech bubble.
- **App shell:**
  - the FORK logo, the sidebar sections, a collapsible icon rail and the bell;
    The sidebar is now a port of the template's own (`template/fork-react/react/app-shell.jsx`, CSS in `styles/fork-shell.css`): its glyph icons, colours and spacing, folding to icons below 1050px and a strip of pages along the top on phones. Unlike the template, it is the same on every page (no Dashboard or Journey-map variants), and a fold button by the logo turns it into the template's floating icon rail (a card 12px off the window's edges; the map runs under it). Unfolding glides it back to the edge as it widens, and the labels fade in. The choice is remembered in the browser. Log out and Sessions moved to the Profile page, as the template's profile row only links there.
  - the floating "Ask your buddy" button, which opens the chat drawer until Phase 2;
  - the onboarding shell: logo, phase progress bar, "Save and exit", Back/Next footer.
- **Backend:** migration `users.buddy` (text, default `penguin`), returned by `/api/auth/me`.
- **Done when:** the shell and an empty page render in both looks, the buddy shows in every pose for every animal, and the old pages still work inside the new shell.

### Phase 1: onboarding

**Status: done (2026-11-28), rebuilt to match the template exactly.**

The first version recreated the screens from screenshots: sizes, colours and positions drifted, and the template's motion was missing. It was rebuilt as a port, not a look-alike:

- **The styles are the template's own.**
  - One deliberate fix to the template: its skill-confidence screen (45%) used its own narrower layout, padded in from both sides. It now uses the same width and footer as every other step.
    To fill the wider column, the page is scaled up 1.25× on screens wider than 1000px, with each skill's scale made a little more compact so three still fit per page, as in the template.
  - `apps/web/src/styles/calm-waters.css` is its onboarding stylesheets, copied verbatim with their `cw-` class names.
  - Only two changes: `rem` sizes are turned into px at the template's 14px root (this app's root is 16px), and the browser's default heading and paragraph margins, which the template relies on, are restored inside the onboarding only.
- **The markup is the template's own.**
  - `components/calm.tsx` and `pages/onboarding/` render the same elements and classes as its `onboardingViews`.
  - `lib/calm.ts` (its hand-drawn SVG objects, scenes and buddy "situations") and `lib/calm-catalog.ts` (its learning formats, practice types, practice settings, levels, directions) are copied from it.
- **The motion is the template's own.**
  - The buddy types each title out (its `buddyDialogue`), and keyboard focus moves to the title on each screen.
  - The learner pass tilts as you drag it, and choice cards ripple and tick.
  - The slider's buddy changes pose with the rating and hops when it lands, and a click on an unrated rail places it.
  - The plan builds one stage at a time, and folds unfold.
- **The behaviour is the template's own.**
  - Sliders start unrated; nothing is pre-filled from the overall level.
  - "Not sure" is kept as its own answer (stored as -1).
  - Every rating is saved as it's made, so paging and Back never lose one.
  - Skills per page follow the window height, as in the template.

Where ours differs, because of our data:

- **Login:** the welcome screen is the login page (email and password). There's no "demo profile" button: it would ship a seeded student's password in the web app.
- **Identity:** the learner card shows the record from the institute (programme, semester, CPI, roll number in the college line). "Edit details" explains that the admin corrects it.
- **Directions:** the three goals we can plan for. "Where could this take me?" uses the template's lines for its matching direction (software for the SDE goals, core engineering for the chemical one). The first experiment is a real module from the knowledge base. There's no "Explore both for two weeks" and no "Enter my own goal": the engine plans one goal.
- **Preferences:** the direction isn't asked again on the learning (77%) and practice (83%) screens: their options follow the goal already chosen. The learning screen has no "Tell your buddy" and no "Choose an easy way to start".
- **Skill check:** our adaptive bank questions instead of the template's three fixed ones. "I'm not sure yet" counts as "not yet" for that topic.
- **Week:** the template's 3/5/7/10 hours, spread and "Edit days", with two changes:
  - "Start next Monday" is replaced by "Plan this semester's courses too", because our engine starts today.
  - A **Ready by** row (target date and the live "does it fit?" check with its options) sits below the week. "Edit days" opens a centred dialog with only the time for each day; protecting commitments waits for the Calendar (Phase 5).
- **First step:** "Mark this step complete" really marks it done. The template's "Open Calendar" is "Open my roadmap" until the Calendar exists.
- **Backend:** migration 0014 adds the onboarding settings, and 0015 the "Tell your buddy" notes and the formats to avoid.

The 17 template screens, adapted to our flow and data:

1. **`welcome`:** login and register in the calm-waters look. The demo profile button logs in as a seeded student.
2. **`identity`:**
   - the learner card is filled from the student's record (college, programme, semester, CPI computed from their grades), with "Edit details";
   - choose a buddy, which sets `users.buddy`.
3. **`goals` → `domain-detail` → `career-compare`:**
   - our 3 goals as cards;
   - the detail screen shows the goal's MUST skills and a first experiment (the first roadmap module);
   - compare shows two goals' skills and their shared foundations, from `goals.json`.
4. **`diagnostic-intro` + `skills-setup`:** an overall level, then a confidence slider per goal skill. These replace the single self-rating and are stored as per-skill priors that seed mastery, instead of one global rating.
5. **`check-intro` → `diagnostic` → `check-done` → `results`:** our existing adaptive diagnostic, with "I'm not sure yet" and "Finish later" (resume from the dashboard).
6. **`preferences` + `practice-setup`:** learning formats and practice types.
   - Stored now. Used by Learn (Phase 3) to pick resources and question types, and given to the buddy as context.
7. **`week-setup`:**
   - hours per week, spread across days, minutes per day (our weekday minutes);
   - the **target date**, and whether to include **this semester's courses**, folded in here because the template has no screen for them;
   - "Edit days & commitments".
8. **`plan-build` → `first-week` → `first-action`:** build roadmap v1 (the existing engine), show the first week with "Why this plan?", then the first step.

- **Backend:** one migration for the settings columns:
  - `skill_confidence jsonb`, `learning_formats text[]`, `practice_types text[]`, `practice_hints text`;
  - plus an onboarding `step` that accepts the new screen ids.
- **Done when:** a new seeded student can finish onboarding end to end, and an existing student's roadmap is unchanged.

### Phase 2: Dashboard, My Buddy and Profile

- **Dashboard:**
  - greeting and date;
  - the **next best step** hero: the next roadmap task, "Why this?" from the plan's reasons, "Start learning" (opens Learn from Phase 3, until then the current task);
  - **today's plan:** today's sessions, done or not, with reschedule;
  - **this week:** the day strip and **weekly learning check** (the week's topics, each a short quiz);
  - **evening check-in:** what you finished and how it felt, stored as a `check_ins` row and given to the buddy and the replanner;
  - **What got in the way?** appears when sessions keep being moved or missed (from plan events);
  - **learning streak.**
- **My Buddy page:**
  - the chat moves from the drawer to a page: buddy art with a speech bubble, suggested prompts, "What I'm using right now" (goal, current chapter, next stop), History (past sessions) and Settings (change buddy, hide the mascot);
  - the floating button opens a compact version on any page;
  - the chat keeps everything it has today: tools, proposals and memory.
- **Profile & settings:** learner details, direction, weekly capacity, learning and practice preferences (each opens its onboarding screen to edit), buddy, skill evidence. Sessions moves under Profile.
- **Done when:** Today, Profile and the chat drawer are replaced, and the old pages are deleted.
- **Status:** **phase 2 is done** (2026-11-29): the old home page, Profile page and chat drawer are replaced.
  - **Profile & settings: done** (2026-11-29). A port of the template's `profile` screen (`react/profile-view.jsx`, the profile tools in `onboarding.js`; CSS in `styles/profile.css`, which also carries the template's blue `--cw-*` palette for the app), on our data: `pages/profile`, `POST /api/me/profile/week`, `DELETE /api/me/chat`.
    - **The learner card:** name, programme and semester, roll number and batch; direction (the goal), weekly capacity (a total and the days by time), learning and practice preferences.
    - **Make FORK work for you** (decided 2026-11-29): Learning formats, Practice preferences (with feedback, difficulty, session length and on a mistake) and Weekly availability open dialogs on the page, with onboarding's choice cards and day form. **A new time for each day re-plans the roadmap from tomorrow**, keeping all its work (today stays as it is); it's refused, with nothing saved, if the goal would no longer fit before the target date. Undo, on Profile or the dashboard's plan band, restores the old roadmap and the old times.
    - **Clear buddy memory** (decided 2026-11-29): in a Danger zone at the bottom of the page, confirmed by typing "clear memory". It deletes what My Buddy remembers (its notes, history, profile and saved transcripts), every conversation, and the onboarding notes for it. The roadmap, progress and the chat's change previews stay.
    - **Profile photo** (decided 2026-11-29): the learner card's avatar (with a camera badge) opens a dialog to add, change or remove a photo. The browser crops the middle square to 256 px; the API checks it's a real JPEG, PNG or WebP (under 2 MB) and re-encodes it with Pillow to a 256 px WebP, so no photo metadata is kept. Stored in Postgres (`user_avatars`, migration 0017; about 20 KB a student at most), served at `GET /api/users/{id}/avatar?v=<version>` to the user and admins, and cached by the browser until it changes. It shows in the sidebar and on Profile; initials stay when there's no photo.
    - **Also on Profile:** choose your mascot (the template's My Buddy settings picker), where you're logged in (log out one device or everywhere else; it was the Sessions page), and the academic record below, in its FORK look, with space between its stats, notes and each semester. Admins keep the Sessions page.
    - **Left out** (decided 2026-11-29): "Change learning goal" (preview only in the template; the goal and target date change through My Buddy), Calm Waters settings, the semester reflection, Discovery interests (no Project Studio yet; "Where you're logged in" takes its place), and (2026-11-29) the card's Learning setup (skill-check score and answers) and the Skill evidence card.
  - **My Buddy: done** (2026-11-28). A port of the template's `my-buddy` screen and drawer (`my-buddy.js`, CSS in `styles/buddy.css`), on our live chat: `components/buddy/` (`chat.tsx`, `use-chat.ts`, `drawer.tsx`) and `pages/buddy`. It's in the sidebar after My Journey.
    - **Conversations** (decided 2026-11-28): the page shows one conversation, with past ones listed under the buddy; opening one reopens it to continue (`POST /api/me/chat/sessions/{id}/open`; the current conversation is the one used last). Memory saves only the part of a transcript it hasn't seen, so a reopened conversation adds just its new messages. "New conversation" is under the list. **A conversation never ends on its own** (decided 2026-11-29): it stays current until the student starts a new one or reopens an older one. The old 15-minute idle timeout and its `CHAT_IDLE_MINUTES` setting are gone.
    - **Page aware:** "Ask your buddy" on any page opens the drawer with that page as context: the chat sends it with each message (`asked_from` in the model's learner state) and suggests questions for it.
    - **Kept simpler than the template** (2026-11-29): the drawer is the conversation, under a bar that names it (its first question, cut short when long) with History and New conversation as icon buttons on the right (no "What I'm using right now" or "Open full page"); the page has no History or Settings buttons and no "What I'm using right now". Neither shows "Suggested questions" under a conversation: the starter questions appear only before the first message. The conversation list is ordered by each conversation's last message, so opening one doesn't move it; writing in one moves it to the top. Choosing a buddy moves to Profile & settings.
    - **Change previews** from the chat use the template's decision card (Apply change / Keep current plan). The old chat drawer is deleted.
    - **Left out** (not chosen): guidance suggestion cards, hiding the mascot, and practice questions in the chat. Also the template's "Guidance preview" note, because our buddy is a live model.
  - **Dashboard: done.** A port of the template's `today` screen (`template/fork-react` `dashboard*.js`, CSS in `styles/dashboard.css`), on our data through `GET /api/me/dashboard` (`routes/dashboard.py`, migration 0016: `check_ins`, `weekly_checks`, `dashboard_state`). Header and streak popover (grace day, repair), next best step with "Why this?" (an evening check-in after 5 pm, "Tomorrow is ready" once saved), today's plan with the activity panel (open its material, take the short check or mark it done, partly done, skip, feedback, and the topic's test and quiz history), this week with the weekly learning check (topics from this week's roadmap, two bank questions each, answer review, recap), the check-in and plan bands, and the dialogs behind them.
  - Differences, because our roadmap is planned in days, not clock times:
    - Activities have no start times, so there's no "Fits at 7:30".
    - **Reschedule unfinished** (one name wherever it appears) moves all unfinished work, today's and any missed, to the coming days with the replanner: keep everything and finish later, or keep the finish date. Undo restores the previous roadmap version.
    - "Make it fit better" adds a first step to the activity (a worked example from the bank, a five-minute start, a goal check) instead of moving it to another time.
    - "Calendar" links go to the Roadmap until Phase 5.
    - Finished roadmap work can't be reopened; skipped work and course self-study can.
  - **Completing work needs proof** (decided 2026-11-28):
    - A learning module is completed by passing a short check: 3 bank questions on its topic, 2 correct (`GET/POST /api/me/plan/check/{module}`). Passing marks it "Verified mastery"; failing shows the answers and records it as partly done. Every answer is practice evidence.
    - A practice test is completed only by taking it.
    - Course self-study, and modules whose topic has no questions yet, are still marked done by the student.
    - The server enforces this: `/plan/done` and the dashboard refuse to tick a module or test done, and "Did it elsewhere" in the check-in doesn't complete them. The Roadmap page's button and onboarding's first step open the check on the dashboard (`/?check=<module>`).
  - Check-ins reach the buddy: the chat's learner state has the last three.
  - Changed from the template (2026-11-28):
    - **Reschedule unfinished** sits under Today's plan, and in the evening check-in once it's saved. It's not in the streak popup or an activity's panel.
    - **The weekly check opens on Saturday** (the demo clock's date), because it's a test of the week. The server refuses answers before then. There's no "Do it later".
    - **The weekly recap** shows check accuracy, topics assessed, days with learning, and the topics learned this week (modules finished this week, by topic, with each topic's check score). Its insights, check history and "Open weekly check" are gone.
    - **An activity's panel** has no "Make it fit better" or "Open in Roadmap". Instead it lists the student's tests and quizzes on that topic (every `score` event: practice quiz, test, module check, weekly check, practical, onboarding skill check), with date and score. "Make it fit better" is still under "Adjust my plan".
  - Kept from the old home page: the demo clock (in the dashboard's footer) and "your results change your roadmap" (a band). The optional course-practice suggestions stay on the Practice page.

### Phase 3: Journey, practice and Playground

Decided 2026-11-29: the Learn flow (Milestone → Watch · Read · Practice → Complete) is dropped, and so is this phase's "done when".

- **My Journey** is the origami islands (`<JourneyMap>`, [journey-islands.md](journey-islands.md)) on the student's live roadmap, at `/journey`: each island is a skill, each stop a topic, and a topic's modules are listed in the details panel. Only roadmap work is shown, not semester courses. `/roadmap` and `/roadmap/map` redirect to it.
- **Practice:** the quiz and practical pages stay, restyled in the template's "Active practice" look, and open from the dashboard, My Journey and My Growth. The Practice list and topic pages, and the sidebar's Practice link, go.
- **Playground:** restyled, in the sidebar under Your space.
- **Removed:** the Roadmap page, the old map (`/recommended-plan`, the poster look, and the FORK restyle at `/recommended-plan-3`), after checking every route that linked to them. `/recommended-plan-2` stays as the public sample of the islands.
- **Status: done** (2026-11-29).
  - **My Journey** (`pages/journey`): `<JourneyMap>` on `/api/me/plan/map`, the student's buddy, reloaded when the plan changes. A module's details offer Check & complete (the dashboard's short check), Take a quiz (or Start the test), and the topic's hands-on tasks (the first four, then all). `/journey?module=<id>` opens a module: the dashboard's activities link there. The shared roadmap types moved into `components/journey-map/plan.ts`.
  - **Only the goal's skills on the map** (decided 2026-11-29): `/api/me/plan/map` leaves out anything from a skill outside the goal. That is course work: tests on course topics, and the reviews a low course-topic score adds from other skills (Flowsheet design after a chemical-technology test, for example). The planner still schedules them, so they stay in the dashboard's daily tasks; their button opens My Journey without picking a stop. None of the three goals needs a prerequisite from another skill, so no goal work is hidden.
  - **In the app:** the map's controls and details panel stand clear of the bell and the floating buddy; on a phone the controls sit above the next-up card. A fix in the islands' camera: the start-up resize no longer stops a flight already under way.
  - **Practice** (`pages/practice`): the quiz is the template's Active practice (a question card with lettered answers and a side card of the quiz's questions) and, at the end, Lesson complete (score, answers, evidence). The hands-on task page and Playground use the same page frame, cards and pill buttons; the code editor and notebook cells are in the FORK colours. The template's generic page classes are in `styles/fork-page.css`, shared with Profile; the practice pieces in `styles/practice.css`.
  - **Links:** every link to the old pages now points to My Journey or a quiz: the sidebar (Roadmap and Practice are gone), the dashboard (and the activity routes the API gives it), onboarding's last step, My Growth and the buddy's page awareness. `/roadmap`, `/roadmap/map`, `/practice` and `/practice/<topic>` redirect.
  - **Removed with them:** the d3 libraries only the old map used, the old sample file, and client code only the old pages used.

### Phase 4: My Growth

- **Skills Atlas:**
  - goal skills grouped into branches (by skill), with practised/total counts from mastery;
  - a "next breakthrough" card, the weakest MUST skill with a suggested practice;
  - the semester filter.
- **Achievements:** the 16 growth badges (first step, second wind, branch out, breakthrough, mastery, …) awarded by rules over events (first practice, a 7-day streak, a skill reaching its required level, …). Stored in an `achievements` table.
- **Portfolio:** graded practicals and written answers as evidence records.
- **Compare two career paths:** two of our goals, the skills each needs, the shared ones, and where the student is now.
- **Done when:** Mastery is replaced and deleted.

### Phase 5: Academics and Calendar

Decided 2026-11-29. Semester Planning (with the elective explorer and course pages) is left out for now, and so is credit transfer (we don't offer it).

- **Acads**, in tabs instead of one long page:
  - **Your courses:** this semester's courses from the record and the catalogue, each with its credits, kind and the topics it teaches (`course_topics.csv`); a course's topics open in a dialog. The credit card shows this semester's credits only, because the institute's credit limit isn't in `rules.json` yet.
  - **Electives:** two tabs. **This term** lists this term's elective slots (department, flexi core, open) with what's chosen; a dropdown picks a course, which first shows the roadmap change card (Apply / Keep current plan), like the buddy's. A slot already registered in the record is locked. **All electives** lists every elective course with search and filters for elective type, semester, and not taken yet.
  - **Minors & double majors:** each with its rules (CPI, backlogs, prerequisites, credits, when to apply) and whether the student meets them today, from the record. No applying.
- **Calendar (Day / Week / Month):** classes from the timetable; mid-sems, end-sems and recess from the academic calendar; each day's roadmap work in the row above the hours (roadmap work is planned by day, not at clock times); the student's own events and tasks (a new `calendar_items` table, no reminders yet); sleep shown and editable, without changing the roadmap yet.
- **Status: done** (2026-11-29).
  - **Acads** (`/acads`, `pages/acads`, `routes/acads.py`, `styles/acads.css`): a port of the template's acads screen (hero, credit card, course and elective cards, pathway rows) in three tabs. Your courses are rows in the Minors tab's layout (decided 2026-11-29, in place of the template's carousel), each with its class times and the skills its topics cover; topics open in a dialog. Electives' This term has a dropdown per slot that posts `POST /api/me/acads/electives` and shows the buddy's decision card in a dialog; All electives has search, type, semester and "Not taken yet". Minors check CPI, active backlogs, "never failed", prerequisite courses and the application semester against the record.
  - **Calendar** (`/calendar`, `pages/calendar`, `routes/calendar.py`, `styles/calendar.css`, migration 0018): a port of the template's calendar (toolbar, week grid, day agenda, month grid, Protected time and weekly cards, entry and routine dialogs). `GET /api/me/calendar?start=&end=` gives each day's classes, academic markers, roadmap work and own items; events and tasks are added, edited, ticked and deleted through `/api/me/calendar/items`; sleep through `PUT /api/me/calendar/routine`. No "Ask your buddy" button: the floating buddy is on every page (decided 2026-11-29). The weekly card counts the roadmap's minutes for the week and links missed work to the dashboard's reschedule.
  - Academics joins the sidebar (Acads, Calendar).
- **Placeholder data, to be replaced by the institute's** (asked for 2026-11-29): class times for every course (`data/seed/roadmap/timetable.json`), open-elective courses from other departments, and a few minors and double majors with their rules (`minors.json`). Each file says it is a placeholder.

### Phase 6: Beyond classes

Each item needs its own short design pass first. Open questions are below.

- **Journey islands:** done early, in Phase 3 (2026-11-29): My Journey is the islands. The template's 30 origami islands; each island is a skill, and zooming into one opens its trail into topics, then modules. One reusable component builds the islands from the roadmap it is given, so any goal or student's roadmap gets its own with nothing drawn by hand. The plan, with a public sample page first, is in [journey-islands.md](journey-islands.md).
- **Interview Studio:**
  - Practice Room: quizzes with hints;
  - Interview Room: spoken or written answers, LLM-graded against a rubric;
  - Simulation Room: timed mixed sets.
- **Project Studio:** projects, professors and internships matched to interests and goal.
- **Study Circles:** small private groups with a doubt board, shared commitments and a library.
- **Decisions (2026-11-29):**
  - **Interview Studio and Study Circles:** "coming soon" pages for now: the template's hero with a "Coming soon" chip and a short list of what each will do. The sidebar gets a Beyond classes section (Interview Studio, Project Studio, Study Circles), the two unfinished ones marked "Soon".
  - **Project Studio** (`/project-studio`): a port of the template's studio on placeholder seed data (`data/seed/studio.json`, made-up professors with `@example.edu` emails, to be replaced by the institute's list).
    - Tabs: For you · Projects · Institutional projects · Professors · Internships/research. Exchanges, University partnerships, Fellowships and the separate Research tab are left out, and so are "Why this fits", the goal-fit percentages, bookmarks, My Studio and "Check readiness".
    - **Projects** are project ideas professors offer students (semester or BTech projects); **Institutional projects** are funded research projects at the institute that take student assistants; **Internships/research** are openings elsewhere (labs, institutes, companies). Each has a professor or coordinator to email.
    - **Apply** opens an email draft to that person, filled in with the student's name, programme, semester and the project. Nothing is saved in the app.
    - "For you" and each list are ordered by how many of the student's goal skills an item uses. A project's page lists its prerequisite courses, ticked when the record shows them passed.
  - **Status: built** (2026-11-29).
    - **Project Studio** (`/project-studio`, `/project-studio/<id>`; `pages/studio`, `lib/studio.ts`, `routes/studio.py`, `styles/studio.css`): `GET /api/me/studio` reads `data/seed/studio.json` (6 professors, 6 project ideas, 3 institutional projects, 6 internships/research openings) and gives each item the goal skills it uses and its prerequisite courses against the record. The page ports the template's hero, search, category tabs, discovery cards, the "For you" feed and the project, professor and programme pages. Apply opens a `mailto:` draft to the professors or the opening's contact with the student's name, programme, semester, roll number and passed prerequisites, and a bracketed line for them to fill in. The styles are every template rule naming a studio class that its studio pages use, taken from the rendered page in cascade order.
    - **Interview Studio** (`/interview-studio`) and **Study Circles** (`/study-circles`): `pages/soon`, `styles/soon.css`, with the template's room cards (three rooms; the six meeting-room tools) shown but not clickable.
    - The sidebar's Beyond classes section: Interview Studio (Soon), Project Studio, Study Circles (Soon).

### Phase 7: admin and cleanup

- The admin student list and editor in the new components.
- Delete the old theme (`lib/styles.ts`, map-poster components and colours) and anything else no page uses.
- Check text contrast and keyboard use on every page, and that the layout works down to a laptop width.
- **Status (2026-11-28):**
  - **Admin: done.** The student list (add, delete) and the student editor (profile, academic record) use the FORK components (`components/fork/ui.tsx`, which gained `Loading` and `ErrorNote`). The template has no admin screens.
    - `components/academic-record.tsx` is shared with the student's Profile page, so it takes `look="fork" | "map"`: admin passes `"fork"`, and Profile keeps the poster look until its move in Phase 2. Then `"map"` goes.
    - `components/profile-fields.tsx` is admin-only, so it's FORK only.
  - **Cleanup so far:** exports nothing used any more are deleted (`labelClass` in `lib/styles.ts`; `starters` and `enjoy` in `lib/calm-catalog.ts`).
  - **Leftovers cleared (2026-11-29):**
    - **Sessions** (`/sessions`, the admin's "Sessions →"): a FORK page with the same "Where you're logged in" card as the student's Profile (`components/sessions-card.tsx`). A student opening `/sessions` is taken to `/profile#sessions`.
    - `components/academic-record.tsx` has only the FORK look (no `look` prop): Profile and admin both used it.
    - `components/plan-bits.tsx` deleted (nothing used it); `Markdown` moved to `components/markdown.tsx`; `IMPORTANCE_TONE` moved from `lib/learn.ts` into My Growth, so `lib/` no longer imports the old components.
    - The old map legend's rules (`.key-area`, `.key-trail`, `.key-pin`, `.key-shared`) deleted from `journey.css`; the pin flag and the markdown styles have their colours written out instead of reading the poster tokens.
    - `/design` (the Phase 0 design-system page) stays as a reference.
  - **Still waiting on other phases:**
    - Deleting the old theme (`lib/styles.ts`, `components/ui.tsx`, the `--color-map-*` and `--font-map-*` tokens, and the poster font on `<main>` in the app layout): only My Growth (`pages/mastery`, with its pieces in `components/learn.tsx`) still uses it, until Phase 4.
    - The contrast and keyboard pass over every page.

## Open questions (for later phases)

- **Project Studio:**
  - where do projects, professors and internships come from: an admin-entered list, a crawl of the department pages, or both?
  - "Goal fit" percentages need a matching rule.
- **Study Circles:** real multi-user groups need invitations, moderation and privacy rules. Is that in scope for this MVP?
- **Interview Studio:** spoken answers need speech-to-text. Written answers only, to start?
- **Watch resources:** who records each module's video: hand-picked, LLM-suggested and reviewed, or skipped?
- **More directions** (AI/ML, data science, cybersecurity, research, product, core engineering): each needs a goal in `goals.json` with skills and levels, and bank questions for its topics.
- **Phones:** the template is desktop-only. Should the new pages also get a phone layout, or only stay usable on small screens?
