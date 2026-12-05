# Personalisation, adaptation and mastery: the simple guide

This is the easy version of [README.md](README.md). The facts are the same. The words are simpler. Read this one first.

It uses three documents from the `docs` folder: the problem statement (the brief), the personalisation strategy, and the mastery criteria. The last two were written by a teammate.

**Where we are now.** The nine bugs in section 5 are fixed. The new mastery rule, the new skill check, re-checks, skill mastery and "ready for the goal" are built. Section 9 lists what is done and what is still open.

## 1. What this is about

The judges give marks in 7 areas. Three of them are about how well our app knows the student. Each is worth 15%, so together they are 45% of the marks.

| Area | The question the judges ask |
| --- | --- |
| Personalisation | Is the plan made for this one student? |
| Adaptation | Does the plan change when the student changes? |
| Mastery evaluation | Can we tell if the student really learned the topic? |

**What we found, in one line:** our planner was good, but the information we gave to the planner was weak.

Think of Google Maps. It finds a very good route. But if you give it the wrong starting point, the route is wrong. Our planner is like that. It builds a correct plan from what it is told. The problem was what it was told about the student.

**What we did about it:** we built one clear rule for "the student has mastered this", and a skill check that changes with the student. The planner itself is the same as before.

## 2. Words you need

| Word | Meaning | Example |
| --- | --- | --- |
| Skill | A big subject area. We have 35 | DSA |
| Topic | One part of a skill. We have 141 | Graphs |
| Module | One study unit inside a topic, with a time in minutes. We have 291. Almost every topic has two | "Shortest paths", 150 minutes |
| Level | A number from 1 to 3. It says how deep the student can go in a topic | 1 = knows the basics, 2 = can use it, 3 = can solve new problems |
| Goal | What the student wants to become. We have 3 | Entry-level SDE |
| Required level | The level a goal needs for a skill | Entry-level SDE needs DSA at level 3 |
| Evidence | Anything that tells us what the student knows | A grade, a quiz answer |
| Gap | How far the student is from what the goal needs | Goal needs level 3, student showed level 1: big gap |
| MCQ | Multiple-choice question | Options A, B, C, D |
| Hands-on task | A task where the student makes something, and our grader tests it | Write code, write SQL, build a DWSIM model |
| Roadmap (or plan) | The list of modules, placed on calendar days | "Monday: Graphs, 60 minutes" |
| Engine | Our Python code that builds the roadmap. It uses no AI. It is in `apps/api/src/api/roadmap/` | |
| Pace | How fast the student studies, compared to the plan | 1.0 = as planned |
| Estimate (BKT) | One number per topic: "how sure are we that the student knows this?" It goes up after a right answer and down after a wrong one. BKT is the name of the formula | 0.2 at the start, 0.95 means "almost sure" |
| Guess rate | The chance of a right answer by luck. The formula needs this number | 0.25 for an MCQ with 4 options |
| Counted answer | An answer we trust enough to change the estimate. See section 8.1 | The first try at a new question |
| Provisional | "Probably knows it, but not proven yet" | A student with a B in the course |
| Re-check | One new question we ask some days later, to see if the student still remembers | 7 days after mastery |
| Timed set | A few new questions or tasks with a clock. It is the proof for "ready for the goal" | 3 coding tasks in 60 minutes |

## 3. How the app works now

Follow one student from start to end.

1. **The admin enters the student's grades.** These come from the institute, so we trust them. But a grade is only a starting point (see step 4).
2. **The student does onboarding.** The student picks a goal, says their overall level, rates their confidence in each skill, takes a short skill check, picks how they like to learn, and sets weekly hours and a target date.
3. **The skill check adapts.** For each skill it starts at a topic that fits the student's rating. Up to 3 questions per topic. A pass moves to a later topic, a miss moves to an earlier one. It stops after 24 questions at most.
4. **The engine gives every topic a state.** There are six states (section 8.2). The important ones:
   - A grade of B or better, or 3 right out of 3 in the skill check: the topic is **Provisional**. The plan skips the first module of the topic and keeps the rest.
   - Enough right answers in a row: the topic is **Mastered**. The plan skips its modules.
   - A finished module: nothing changes. Finishing is not proof of learning.
5. **The engine builds the roadmap.** It takes every module the goal needs, removes what the states allow, and puts the rest on calendar days. Then a second piece of code (`roadmap/verify.py`) checks the plan for mistakes.
6. **The student studies.** Each module ends with a 3-question check. There are also topic quizzes, a weekly check on Saturday, hands-on tasks and written answers. Every answer is saved. Only some answers are "counted" (section 8.1).
7. **New answers can change the roadmap.** When the student opens Home, it shows "your results change your roadmap", with a list of what changes and why. If the student accepts, a new version is saved.
8. **Mastered topics are checked again.** After 7 days, then 14, then 28, one new question appears in the weekly check.

The app keeps two things apart, which the brief asks for:

- **Completed:** the student finished the module.
- **Demonstrated:** the student proved it with counted answers.

## 4. What onboarding asks, and what uses it

| We ask the student | Before | Now |
| --- | --- | --- |
| Goal | Used | Used |
| Weekly hours and target date | Used | Used |
| Skill check answers | Used, but too strongly | Used, with the new rule |
| Overall level (beginner, intermediate, advanced) | Not used | Used: it decides where the check starts for a skill the student marked "Not sure" |
| Confidence per skill (5 steps) | Almost not used. The two lowest steps removed the skill from the check | Used: it decides the topic where the check starts. No rating removes a skill |
| Session length (in practice style) | Not used | Used: 5–10 min gives 3 questions in a quiz, 15–30 min gives 5, 30+ min gives 10 |
| Learning formats, practice types, notes to the buddy, things to avoid | Not used. Even the chat did not see them | The buddy sees them with every message. The plan still does not use them, because our modules have no videos or notes to choose from |

## 5. The nine bugs, and how each is fixed

### Bug 1: Everyone got the same questions

- **What you saw:** you pick "Beginner" or "Advanced", and the questions are the same.
- **Why:** our 2,564 MCQs have no "easy, medium, hard" tag. The old code picked a question from its position only (`pool[(asked * 7) % len(pool)]`), and always started from the first topics.
- **Fixed:** the check now adapts by topic (section 8.5), and the questions are shuffled per student. Code: `apps/api/src/api/diagnostic.py`.
- **Proof:** three ratings start at three different topics. For DSA: "Just starting" starts at Asymptotic complexity, "On my own" at Heaps, "Can teach others" at Dynamic programming.

### Bug 2: A low rating meant no check at all

- **What you saw:** you rate every skill "Just starting". The app asks zero questions.
- **Fixed:** a low rating now means "start at the first topic". With all low ratings and every answer wrong, the check asks 11 questions, one per skill.

### Bug 3: Two right answers meant "you mastered the topic"

- **What you saw:** the student answers a few easy questions right, and many hours of study disappear from the plan.
- **Example, before:** 3 of 3 on the check of the first Graphs module removed all four Graphs modules. That is 9 hours.
- **Why:** the old code wrote the level the goal needs on every score, not the level the questions tested.
- **Fixed:** there is no level on a score any more. The level comes from the topic's state. Now 3 of 3 on that check finishes that one module. The topic is "Learning" with an estimate of 0.948, and the other three Graphs modules stay.

### Bug 4: A grade of C- counted the same as A*

- **Why:** the file `data/knowledge_base/policy.json` had grade points in it (A* = 10, C- = 5) where the engine wanted small levels. Grade D was missing.
- **Fixed:** the file now says: B or better is a strong pass (2), B- to D is a weak pass (1). A strong pass makes the topic Provisional. A weak pass is shown as "weak grade" on My Growth. On the roadmap a grade covers the course's topics up to level 2 (strong) or 1 (weak): a short test-out check where there are questions, trusted where there aren't.
- **Why it matters:** the brief has this case: "the student wants data science but has a weak grade in linear algebra". Now we can see a weak grade.

### Bug 5: The pace number was fake

- **What happened before:** we never measured time. The code wrote "time spent = planned minutes of the first piece". After ten modules the engine thought the student was faster and cut the plan from 197.5 to 173.1 hours.
- **Fixed:** the app sends no time at all now. Pace stays at 1.0 and the plan does not shrink by itself. Real time measurement is still to build.

### Bug 6: A fast "I'm not sure yet" was ignored

- **Why:** any answer under 2 seconds was treated as a guess. But "I'm not sure yet" is an honest answer, and it is often fast.
- **Fixed:** "I'm not sure yet" always counts, as a wrong answer. Code: `apps/api/src/api/answers.py`.

### Bug 7: "Do this later" never came back

- **Fixed:** Home shows a "Take your skill check" card until the check is taken. The page is `/skill-check`. The student can also take another round any time.

### Bug 8: The result screen said the same thing to everyone

- **Fixed:** for each skill the screen now shows what you said, where the check started and why, what it found, and what your plan does about it. Example: "Skips 'Big-O and counting steps' (1h 30m): you passed its topic."

### Bug 9: The same question could count two times

- **What happened before:** a quiz showed questions the student got wrong before. The student had already read the explanation, so the second try was easy. But the app counted it as fresh proof.
- **Fixed:** only the first try at a question counts. A second try is still good practice. The app tells the student: "You have answered this question before, so this time is practice."

## 6. What works now, and what is still missing

### Personalisation

| Works now | Still missing |
| --- | --- |
| The plan uses the goal, the grades, the check results, the weekly hours and the institute calendar | Modules have no learning resources (links, videos, notes). So "I like videos" has nothing to choose from |
| A weak grade and a strong grade give different plans | The institute credit limit is empty in `rules.json`, so it is not checked |
| A confident student who is right gets a shorter plan than a careful one | Student rules like "do not put these two courses in the same semester" do not exist |
| The buddy knows the student's preferences | We do not recommend electives or minors. Projects and internships are not in the plan |
| Every plan is checked by the verifier | We have 3 goals. The brief also talks about higher studies, UPSC and startups |

### Adaptation

| Works now | Still missing |
| --- | --- |
| Every counted answer moves the topic's estimate | The plan changes only when the student opens Home and clicks accept |
| A topic with 10 answers and no mastery is marked "Stuck" | A stuck student does not get a different video or text. We only offer a worked example |
| Mastered topics come back for a re-check on their own | We do not notice "the student wants X, but the evidence says X is weak" |
| The student sees a preview with reasons and must accept it | A rejected change is not remembered, so it comes back |
| When a request is impossible, we say why and offer what is possible | The student cannot refuse one module or one course |

### Mastery evaluation

| Works now | Still missing |
| --- | --- |
| Three levels: topic, skill, goal | We have not compared the AI's grades with grades from people |
| The skill check adapts by topic | Our questions are not reviewed by a teacher |
| One lucky answer is never enough. A repeated question never counts | Mistake tags, hints and question templates (our data does not have them) |
| A written answer is graded 3 times | The seed has 6 students. The brief asks for 50 to 100 |
| A mastered topic is tested again later | |

## 7. What we decided

We had four different ideas about mastery: what the old code did, what the first version of this guide said, what the mastery criteria document says, and what the strategy document says. I compared them and tested the rules. Here is what we picked.

### First, a test with fake students

I wrote a small program, [`rules_sim.py`](rules_sim.py). It creates 20,000 fake students for each rule. For a fake student we know the truth: does this student really know the topic or not? So we can count how often a rule is wrong.

| Rule | A student who only guesses is marked "mastered" | A student is marked "mastered" before really knowing | Answers needed by a student who really knows it |
| --- | --- | --- | --- |
| Before: 2 right out of 2 | 27.6% | 23.0% | 2 |
| Estimate reaches 0.80 after 3 answers | 22.7% | 20.0% | 3 |
| Estimate reaches 0.95 and the last 3 are right, guess rate 0.20 | 9.7% | 9.0% | 3 |
| **The same, with guess rate 0.25 (we picked this)** | **2.9%** | **2.7%** | **4** |

How to read it: with the old rule, about 1 student in 4 was told "you mastered this" when it was not true. With the rule we picked, it is about 1 in 37. The cost is small: a student who really knows the topic answers 4 questions, not 2.

Why does the guess rate matter? An MCQ has 4 options, so a lucky guess is right 25% of the time. The old code said 20%. So it trusted every right answer a little too much.

### The choices

| Question | We picked | Why |
| --- | --- | --- |
| How do we measure mastery? | One estimate per topic, updated after every counted answer | Before, we had two different methods, and the weaker one controlled the plan |
| When is a topic mastered? | The estimate is 0.95 or more, and the last 3 counted answers are right | The test above |
| Which answers count? | Only the first try at a question, not too fast, and not after seeing the answer | Fixes bugs 6 and 9 |
| What does a pass in the skill check do? | It makes the topic Provisional: we skip only the first module. A later module stays, and its check proves it | A short check is not strong proof |
| How does the skill check adapt? | By topic. A confident student starts at a later topic. A pass moves forward, a miss moves back | We do not need "easy/hard" tags on 2,564 questions. So **the question bank did not change** |
| What does a grade do? | B or better: the topic starts as Provisional, and the estimate starts at 0.45 (not 0.20). B- to D: a weak pass, and we flag it. Either one covers the course's topics up to level 2 or 1 on the roadmap | A grade is an average over many topics, and it gets old |
| Do students forget? | Yes. We re-check after 7 days, then 14, then 28 | The mastery document's formula would re-check after 2 days, which is too early for its own "7 days" rule |
| What if a student is stuck? | After 10 counted answers with no mastery, the topic is marked Stuck | Asking the same quiz again does not help |
| How do we grade written answers? | The AI grades 3 times and the middle grade is used. If the 3 grades are far apart, the answer does not count | One AI grade is not reliable enough |
| How does a student reach level 3? | Pass a hands-on task on the topic, at the first full submit | Level 3 means "can solve new problems". An MCQ cannot show that |

How much does an all-correct skill check remove from a 211.5-hour plan?

| The student said | Before | Now |
| --- | --- | --- |
| A low rating | 52 hours removed, nothing kept to prove it | 12 hours removed, 8 hours kept to prove it |
| "On my own" | The same 52 hours, same questions | 26 hours removed, 26 hours kept to prove it |
| "Can teach others" | The same 52 hours | 47.5 hours removed, 51.5 hours kept to prove it |

So now the student's own rating matters, and nothing disappears without a module left to prove it.

## 8. The design, step by step

### 8.1 Which answers count

An answer changes the estimate only when all of these are true:

1. It is the student's **first try** at this question.
2. It took **2 seconds or more** (where we measure the time). Faster than that is a guess.
3. The student did **not see the answer before** as a worked example.
4. For a written answer: the three AI grades agree.

"I'm not sure yet" always counts, as a wrong answer. Everything else is still saved, and it is useful practice. It just does not move mastery. The app tells the student when an answer was practice only.

### 8.2 One topic has six states

```mermaid
stateDiagram-v2
    state "Needs refresh" as Refresh
    [*] --> Unknown
    Unknown --> Learning: first counted answer
    Unknown --> Provisional: passes the skill check, or a strong grade
    Provisional --> Mastered: confirmation correct
    Provisional --> Learning: confirmation wrong
    Learning --> Mastered: the mastery rule passes
    Learning --> Stuck: 10 counted answers, not mastered
    Stuck --> Learning: new method
    Mastered --> Refresh: re-check due
    Mastered --> Learning: three wrong in a row
    Refresh --> Mastered: recall correct
    Refresh --> Learning: recall wrong
```

| State | In simple words | What the plan does |
| --- | --- | --- |
| Unknown | We know nothing about this topic | Keeps every module |
| Provisional | Probably knows it, but not proven | Skips the first module. Keeps a later one, to prove it. If the topic has only one module, it stays |
| Learning | Working on it | Keeps every module. If the estimate is under 0.40 after 3 answers, a review of the topic before it comes first |
| Mastered | Proven | Skips the modules up to level 2. Level 3 modules need a hands-on task too |
| Stuck | 10 counted answers, still not mastered | Nothing changes in the plan. My Growth says so, and a worked example is the new way in |
| Needs refresh | Was mastered, but 7, 14 or 28 days have passed | One new question in the weekly check. If it is wrong, the topic is Learning again |

Every state has a reason line on My Growth. Example: "Mastered on 12 Nov: the last three answers were correct, estimate 0.99."

**A worked example.** The topic is Graphs. The student has no grade for it, so the estimate starts at 0.20.

| Answer | Estimate after it | State |
| --- | --- | --- |
| (start) | 0.20 | Unknown |
| Right | 0.53 | Learning |
| Right | 0.82 | Learning |
| Right | 0.948 | Learning. Very close, but not yet 0.95 |
| Right | 0.99 | **Mastered** |

Now a different student, who gets the third answer wrong:

| Answer | Estimate after it | State |
| --- | --- | --- |
| Right, right | 0.82 | Learning |
| Wrong | 0.44 | Learning. One wrong answer costs a lot |

And a student with a grade of B in the course: the estimate starts at 0.45, and three right answers reach 0.98. So a good grade saves one question.

Some topics are "gateway" topics: three or more other topics depend on them. We have 12. For these the bar is 0.98, not 0.95.

### 8.3 A skill

A skill (for example DSA) is mastered when four things are true:

1. **Coverage:** every topic the goal needs in this skill is Mastered.
2. **No hole below:** the topics that come before it are not Unknown or Learning.
3. **Memory:** the student passes re-checks 7 days or more after mastery (3 of 3, or 4 of 5).
4. **New problems:** the student passes hands-on tasks in the skill (3 of 4, at the first full submit). If a skill has no hands-on tasks, a timed quiz is used: 10 new questions in 12 minutes, 70% to pass.

On My Growth each rule shows "passed", "not yet" or "evidence missing". "Evidence missing" is not a fail. It means we have not asked yet.

### 8.4 The goal

The student is "ready for the goal" when the gap is small, no skill is unknown, every must-have skill is mastered, the plan passes the academic rules, and the student passes the goal's own test:

| Goal | The test |
| --- | --- |
| Entry-level SDE | 2 timed coding tests (3 new tasks in 60 minutes, 2 of 3 must pass every hidden test). And 2 mock-interview sets (3 written answers in 45 minutes, 3 of 4 on the rubric) |
| Backend SDE | The same, and 70% on a timed SQL set (3 SQL tasks in 45 minutes). The bank had one SQL task; I wrote four more, so this works now |
| Chemical core trainee | 70% on 2 timed mixed sets (12 new questions in 15 minutes), and 2 DWSIM tasks passed |

The student starts a timed set from My Growth. The clock cannot be paused. A set uses only questions the student has never seen.

A grade never proves the goal. And if evidence is missing, we say "evidence missing". We never say "the student cannot do it".

One data problem is fixed: 100 hands-on tasks (60 FreeCAD, 40 OpenFOAM) belonged to two skills that our knowledge base did not have, so no student could see them. I added the two skills, their 5 topics and 10 draft modules, and the Chemical core trainee goal now lists both as optional skills. That is 17.5 hours of optional work in a chemical plan.

### 8.5 The skill check

- **Where it starts.** For each skill, take the topics in teaching order. A student who says "Just starting" or "With a guide" starts at the first topic. "On my own" starts in the middle. "Can teach others" starts at the last topic.
- **How it moves.** Up to 3 questions per topic. Three right answers: pass, move to a later topic. A wrong answer that pulls the estimate under 0.40: stop this topic, move to an earlier one.
- **Skills take turns.** One topic from the most important skill, then one from the next, and so on. So 24 questions reach many skills.
- **What a pass means.** The topic becomes Provisional. The topics before it in the same skill, if they are not harder, become Provisional too. We call this "inferred". Not Mastered.
- **Different questions for different students.** The questions are shuffled using the student's id. Two students get different questions. A second round never repeats a question.
- **Still short.** 24 questions at most.

**Example.** DSA has 8 topics. A student says "Can teach others". The check starts at topic 8 (Dynamic programming). The student gets it wrong, so the check moves back to topic 4 (Trees). Three right answers there: topic 4 becomes Provisional, and so do topics 1 to 3. The check then tries topic 6. In the end the plan spends its time on the later topics, where this student is weak. A beginner would start at topic 1 and get a different check.

## 9. What is built, and what is left

### Step 1: Fix what was wrong. Done

1. A module check finishes its module and nothing more (bug 3).
2. The grade table in `policy.json` is fixed (bug 4).
3. No fake time is sent (bug 5).
4. "I'm not sure yet" always counts (bug 6).

### Step 2: One mastery model. Done

1. `api/answers.py` decides which answers count. It works this out each time it reads the answers, so old answers follow the new rule too.
2. `api/roadmap/evidence.py` keeps one estimate per topic and works out the six states.
3. `api/roadmap/state.py` gives these states to the engine. The rest of the engine has three small changes.
4. My Growth shows the state and its reason.
5. Tests: 78 tests in `apps/api/tests/`.

### Step 3: The new skill check. Done

1. It starts from the student's rating and moves forward or back.
2. Questions are shuffled per student.
3. New result screen. The check is on Home if it was skipped.

### Step 4: Skill and goal. Done

1. Re-checks after 7, 14 and 28 days, inside the weekly check.
2. The four skill rules.
3. Timed sets, and a "Ready for the goal" list on My Growth.
4. Written answers are graded three times.
5. New data, added after you said yes: 4 SQL tasks in the bank, and the FreeCAD and OpenFOAM topics in the knowledge base.

### Step 5: Use what the student told us. Mostly open

1. Done: the buddy sees the preferences.
2. Done: session length sets how many questions a quiz has.
3. Open: add 1 to 3 resources to each module, each with a format tag (video, reading, practice), and show the student's preferred format first. Note: a preference changes **how** the student learns a module. It never removes practice.
4. Open: show the student what we know about them, with a "this is wrong" button.
5. Open: student rules (credit cap, "not together") and the institute credit limit.

### Step 6: Adapt without waiting for the student. Open

1. Open: rebuild the plan after every quiz, and send a message from the buddy when something real changes.
2. Half done: a topic is marked Stuck after 10 counted answers, and a worked example un-sticks it. A different resource and a mentor suggestion are open.
3. Open: interest against evidence. If an important skill is still a big gap after extra help and a new test, the buddy opens a conversation. The student decides. The buddy never changes the goal by itself.
4. Open: remember rejections. If the student says "not this module", lock it out and rebuild around it.
5. Open: recommend electives and minors. This needs real elective data first.

## 10. How to check it yourself

- **Run the tests:** `cd apps/api && uv run pytest`. All 78 must pass. They need no database.
- **Run the fake-student test:** `python3 docs/personalisation/rules_sim.py`. The wrong-mastery number must stay at 5% or less. It is 2.7%.
- **Skill check in the app:** log in as a student who has not done onboarding. Rate every skill "Just starting" and look at the first question. Then log in as another student, rate "Can teach others", and look again. The topics and the questions are different.
- **Results screen:** after the check, open each skill card. It says what you said, what the check found, and what the plan skips.
- **My Growth:** open a skill. Each topic has a state and a reason. The top box lists the checks for "Ready for the goal".
- **Re-check:** master a topic (4 right answers in a quiz). On Home, use the demo clock: "+7 days", then "Next day" until Saturday. The weekly check now has that topic with "Re-check, one question".
- **Many students:** we have 6 students in the seed. The brief asks for 50 to 100. This is still to do.
- **AI grading:** the team grades 30 written answers by hand, and we compare. This is still to do.
