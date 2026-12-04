"""Two weeks of sample use for the eleven seeded students (data/seed/students.csv), for demos on the dev database.
Not a migration: it never runs on its own, only when someone types it.

    uv run python scripts/seed_journeys.py           # reset the eleven students, then give each a goal and history
    uv run python scripts/seed_journeys.py --remove  # reset them again (back to before onboarding), circles removed

What each student gets, from the day they "onboarded" (most 14 days ago, two newcomers 3 days ago):

- a goal from a domain (AI-ML, SDE, finance or chemical tracks), a target date, daily minutes and preferences;
- the skill check: three questions on each topic they say they know, then a short quiz, a written answer and (where
  the goal needs level 3) a hands-on task on it. The roadmap skips only what that evidence masters, as in the app:
  nothing is claimed on their word, so My Journey and Mastery agree. A topic with no quiz in the bank, or not
  mastered by the answers, stays on the roadmap to learn;
- a roadmap built as of that day (and, for those who fell behind, a second one rebuilt mid-way). Studying starts
  after onboarding; a topic a module check masters is left for the evening, and next morning they accept the
  "Update my roadmap" Home offers, so nobody goes on studying what Mastery already shows as mastered;
- the plan's activities done, partly done or skipped day by day, following the student's habits. A module with
  quiz questions is completed through its check: real bank questions, answered right or wrong by the student's
  level, and for some a written answer (one of the item's own example answers, marked against its guide) or a
  hands-on task with a grader score;
- the Saturday weekly check, evening check-ins with mood and notes, a couple of activity ratings, calendar items;
- two conversations with the buddy, written by hand for each student;
- four Study Circles (goal-matched) with posts, doubts and replies, shared links, "can help with" items, one past
  video call with its summary and transcript, and one coming up.

Every student is reset first, like Profile's "Delete profile" (login and academic record kept), so the history is
consistent; anything done on these accounts by hand goes. The run is the same every time (fixed random seeds),
relative to today's date. Nothing calls the model.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from api import answers, bank, engine, llm
from api.db import connect, redis_client
from api.engine import kb
from api.reset import reset_profile
from api.roadmap import tracks as T
from api.roadmap.build import build_plan
from api.roadmap.state import build_state
from api.routes.plan import needs_check

Conn = Any
SPAN = 14  # days of history


# ---------------------------------------------------------------- the students


@dataclass
class Student:
    email: str
    domain: str
    tracks: list[str]
    months: int  # target date, months ahead
    minutes: list[int]  # Monday..Sunday
    follow: float  # share of the planned activities done
    skill: float  # chance a quiz question is answered right
    written: str  # the example answer their written answers look like: strong | middle | weak
    practical: float  # their usual hands-on score
    days: int = SPAN  # days since onboarding
    reflect: float = 0.8  # chance of an evening check-in
    moods: list[int] = field(default_factory=lambda: [3, 2, 3, 4, 3])
    formats: list[str] = field(default_factory=list)
    buddy: str = "penguin"
    replan: bool = False  # fell behind: a second roadmap mid-way
    pause: bool = True  # Profile's exam pause: no roadmap tasks around exams (off: they keep going, lighter)
    rest: int = 2  # exam pause: days off after the exams, then `ramp` days easing back in
    ramp: int = 5
    known: list[str] = field(default_factory=list)  # topics (or topic-id prefixes) they said they know at onboarding
    chats: list[tuple[int, list[str]]] = field(default_factory=list)  # (days ago, user/buddy turns)
    calendar: list[tuple[int, str, int | None, int | None, str]] = field(default_factory=list)  # (day offset, title, start min, minutes, kind)
    notes: list[str] = field(default_factory=list)  # check-in notes, used in turn


STUDENTS: list[Student] = [
    Student(
        "aarav.mehta@mycollege.edu", "aiml", ["classical_ml"], 7, [120, 120, 90, 120, 90, 180, 150],
        rest=1, ramp=2,
        known=["core_programming.python_basics", "aiml_python_data.python_programming", "aiml_python_data.numpy_scientific_python", "aiml_math_statistics.linear_algebra_core", "aiml_math_statistics.calculus_single", "aiml_math_statistics.probability_basics"],
        follow=0.8, skill=0.72, written="middle", practical=0.75, buddy="owl", formats=["all_vid", "all_nb"],
        notes=["Gradient descent finally clicked after the notebook.", "Long day, did the quiz anyway.", "Regularisation is still fuzzy.", ""],
        chats=[
            (9, [
                "Why does my model do great on training data but badly on the test set?",
                "That's overfitting: the model learned the noise in the training data as if it were a pattern. Three things usually help: more data, a simpler model, or regularisation, which adds a cost for large weights. Your plan has Regularization next week, and the Model evaluation module shows how to spot it with a validation curve.",
                "So should I just use fewer features?",
                "It's one option, but try regularisation first: it keeps the features and shrinks the ones that don't help. Compare training and validation error as you raise the penalty; the best value is where validation error is lowest.",
            ]),
            (2, [
                "Can I move tomorrow's module to Saturday? I have a lab.",
                "Saturday has room for it, so your finish date wouldn't change. I've prepared the change: accept it on the card and it's done.",
                "Actually I'll squeeze it in tonight, leave it.",
                "Okay, nothing changes. Good luck with the lab!",
            ]),
        ],
        calendar=[(1, "Thermo lab report due", None, None, "task"), (3, "Kaggle study group", 18 * 60, 90, "event")],
    ),
    Student(
        "diya.raghavan@mycollege.edu", "sde", ["dsa"], 4, [150, 150, 150, 150, 120, 240, 240],
        pause=False,
        known=["sde_programming.", "sde_software_engineering.shell_and_dev_tooling", "sde_software_engineering.version_control", "sde_data_structures_and_algorithms.stacks_queues_lists", "sde_data_structures_and_algorithms.algorithm_efficiency", "sde_data_structures_and_algorithms.sorting_and_searching", "sde_data_structures_and_algorithms.trees_and_traversals"],
        follow=0.92, skill=0.88, written="strong", practical=0.9, buddy="fox", formats=["sde_cp", "all_yt"],
        moods=[4, 3, 4, 4, 3], reflect=0.9,
        notes=["Solved the graph problems without hints.", "Mock with Kabir went well.", "Two DP problems, one needed a hint.", "Good day."],
        chats=[
            (11, [
                "How do I know when to use BFS instead of DFS?",
                "Use BFS when you need the shortest path in an unweighted graph, or anything 'fewest steps': it explores level by level. DFS is simpler for 'is there a path', cycles, topological order and backtracking. Most interview problems that say 'minimum moves' are BFS.",
                "And for weighted graphs?",
                "Then Dijkstra's algorithm, which is BFS with a priority queue keyed on distance. It's in your Shortest paths module, right after graphs.",
            ]),
            (3, [
                "I've been doing well on the checks. Am I on track for placements?",
                "You are ahead of your plan, and your module checks have been passing first time. Your weakest area is Memoization and dynamic programming, where your last written answer missed the base case. One more DP set this week and you'd be ready to start timed mocks.",
            ]),
        ],
        calendar=[(2, "Mock interview with Kabir", 18 * 60, 60, "event"), (5, "Amazon OA", 10 * 60, 90, "event")],
    ),
    Student(
        "kabir.singh@mycollege.edu", "sde", ["dsa"], 8, [120, 120, 120, 120, 120, 180, 120],
        pause=False,
        known=["sde_programming.", "sde_software_engineering.shell_and_dev_tooling", "sde_software_engineering.version_control", "sde_data_structures_and_algorithms.stacks_queues_lists", "sde_data_structures_and_algorithms.algorithm_efficiency"],
        follow=0.85, skill=0.8, written="middle", practical=0.8, buddy="dragon", formats=["sde_cp"],
        notes=["Hashing done. Posted a doubt in the circle.", "Greedy vs DP still confusing.", "Helped Rohan with recursion.", ""],
        chats=[
            (7, [
                "When should I pick greedy over dynamic programming?",
                "Greedy works when a locally best choice can never be wrong later, which you can usually prove with an exchange argument. If you can find a small counter-example where the greedy choice fails, the problem needs DP. Try it on coin change with coins 1, 3, 4 and amount 6.",
                "Greedy gives 4+1+1, but 3+3 is better. Got it.",
                "Exactly. That's the test to run before committing to greedy.",
            ]),
            (1, [
                "How does the weekly check work? I've never done one.",
                "It opens on Saturday: two questions on each topic you finished that week, about six minutes in all, plus one re-check on a topic you mastered a while ago. Right answers on questions you haven't seen before count towards mastery; ones you've met before are practice.",
            ]),
        ],
        calendar=[(2, "Mock interview with Diya", 18 * 60, 60, "event"), (4, "Football practice", 17 * 60, 90, "event")],
    ),
    Student(
        "meera.iyer@mycollege.edu", "sde", ["full_stack"], 6, [90, 90, 90, 90, 90, 120, 240],
        pause=False,
        known=["core_programming.python_basics", "sde_software_engineering.shell_and_dev_tooling", "sde_software_engineering.version_control", "sde_web_development.html_css_javascript"],
        follow=0.82, skill=0.76, written="middle", practical=0.82, buddy="cat", formats=["all_proj", "all_yt"],
        notes=["Built the flexbox layout from the module.", "Demo day prep.", "SQL joins practice.", ""],
        chats=[
            (8, [
                "What's the difference between a JOIN and a subquery? They seem to give the same results.",
                "Often they do. A JOIN combines rows from two tables side by side; a subquery computes something first and uses it in a filter or a column. JOINs are usually easier to read when you need columns from both tables; a subquery is clearer for 'rows where value is above the average'.",
            ]),
            (2, [
                "I want to spend more time on my portfolio project this weekend. Can the plan take less on Saturday?",
                "I can drop Saturday from 240 to 120 minutes. That pushes your finish date by two days. Should I make the change?",
                "Yes, do it.",
                "Done. Saturday now has 120 minutes; the work that no longer fits moves to the coming days.",
            ]),
        ],
        calendar=[(4, "Projects circle demo day", 11 * 60, 60, "event"), (1, "Deploy portfolio to Vercel", None, None, "task")],
    ),
    Student(
        "rohan.das@mycollege.edu", "sde", ["dsa", "backend"], 6, [120, 90, 120, 90, 60, 180, 180],
        known=["core_programming.python_basics", "sde_programming.python_classes_oop", "sde_programming.exceptions_and_files", "sde_software_engineering.shell_and_dev_tooling", "sde_software_engineering.version_control", "sde_data_structures_and_algorithms.stacks_queues_lists"],
        follow=0.55, skill=0.55, written="weak", practical=0.5, replan=True, buddy="rabbit", reflect=0.65,
        moods=[2, 1, 3, 2, 2], formats=["all_vid"],
        notes=["Couldn't finish the DP module.", "Exams drained me.", "Recursion makes more sense after the circle thread.", "Missed today, family function."],
        chats=[
            (10, [
                "I keep failing the dynamic programming check. I don't get it at all.",
                "That's normal for DP: it's the hardest topic on your plan. Let's slow it down. Start with plain recursion for Fibonacci, then add a dictionary to remember answers you've already computed. That dictionary is memoisation, and it's the whole idea. Open the worked example on the module page before you retry the check: it walks through exactly this.",
                "Okay, I'll try that first.",
            ]),
            (7, [
                "I'm behind on everything after exams.",
                "You missed a few activities, and exams were in the middle of it. I rebuilt the plan from where you are: nothing is lost, the missed modules are spread over the next ten days, and your target date still holds if you keep to about 90 minutes a day.",
                "Okay that sounds doable.",
            ]),
        ],
        calendar=[(1, "Family function", None, None, "event"), (3, "DSA circle call", 19 * 60, 60, "event")],
    ),
    Student(
        "sana.qureshi@mycollege.edu", "chemical", ["transfer"], 9, [60, 60, 60, 60, 60, 120, 120],
        follow=0.9, skill=0.7, written="middle", practical=0.7, days=3, buddy="penguin", formats=["all_vid"],
        notes=["First day! Material balances are fun.", "Watched the dimensional analysis video twice."],
        chats=[
            (2, [
                "I'm in first year. Is it too early to plan for heat and mass transfer?",
                "Not at all. Your roadmap starts with the foundations you'll need anyway: material and energy balances, dimensional analysis and some Python. Heat transfer itself comes after those, so you're learning ahead of your courses, not skipping them.",
            ]),
        ],
        calendar=[(2, "Chemistry tutorial", 10 * 60, 60, "event")],
    ),
    Student(
        "ananya.krishnan@mycollege.edu", "aiml", ["llm_apps", "nlp"], 4, [150, 150, 150, 150, 150, 240, 180],
        pause=False,
        known=["aiml_math_statistics.", "aiml_python_data.", "aiml_classical_ml.ml_fundamentals", "aiml_classical_ml.linear_regression", "aiml_classical_ml.logistic_regression"],
        follow=0.95, skill=0.9, written="strong", practical=0.92, buddy="owl", formats=["all_nb", "all_proj"],
        moods=[4, 4, 3, 4, 4], reflect=0.9,
        notes=["Built a small RAG demo over my notes.", "Prompting module was quick.", "Helped Ishita with backprop in the circle.", "Good."],
        chats=[
            (12, [
                "What chunk size should I use for RAG over lecture notes?",
                "Start around 300 to 500 tokens with a 10 to 20 percent overlap, and measure: take 20 questions you know the answers to and check whether the right chunk comes back in the top 3. Smaller chunks give precise matches but lose context; larger ones the opposite.",
                "And should I rerank?",
                "If your top-3 recall is under about 80 percent, a reranker usually helps more than changing the chunk size. Your LLM application module has a notebook comparing both.",
            ]),
            (2, [
                "I'm almost done with the LLM apps part. What should I do after the roadmap?",
                "The LLM-apps part is nearly done; NLP and fine-tuning come next. Once you've mastered agents you'll get a 'prove it' task: build a small tool-using agent and submit it. After that, the MLOps track would be the natural next step for deploying what you build. Want me to show what adding it would do to your dates?",
            ]),
        ],
        calendar=[(1, "Internship interview (ML)", 15 * 60, 60, "event"), (6, "Submit thesis draft", None, None, "task")],
    ),
    Student(
        "vikram.patel@mycollege.edu", "cbf", ["corporate_finance", "investments"], 6, [90, 90, 90, 90, 90, 150, 120],
        rest=1, ramp=2,
        known=["cbf_financial_accounting.accounting_role_and_financial_statements", "cbf_investments_markets.financial_markets_institutions", "cbf_management_strategy.management_foundations", "cbf_managerial_accounting.managerial_cost_concepts", "cbf_marketing.marketing_fundamentals"],
        follow=0.86, skill=0.72, written="middle", practical=0.72, buddy="fox", formats=["all_vid", "all_proj"],
        notes=["NPV vs IRR finally makes sense.", "Ratio analysis practice.", "Watched the market news instead, oops.", ""],
        chats=[
            (9, [
                "Why can NPV and IRR disagree on which project is better?",
                "IRR assumes cash flows are reinvested at the IRR itself, and it ignores the project's size. A small project can have a higher IRR but add less value than a big one. When they disagree on mutually exclusive projects, go with NPV: it measures the value added in rupees.",
            ]),
            (3, [
                "Can I add personal finance to my goal? I want to start investing.",
                "Adding the Personal finance and trading track brings in 6 topics, about 14 hours. At your current pace it moves your finish date by about 9 days. Shall I prepare the change for you to look at?",
                "Not yet, maybe after exams.",
            ]),
        ],
        calendar=[(3, "Finance club: stock pitch", 17 * 60, 90, "event"), (5, "CFA reading", None, None, "task")],
    ),
    Student(
        "ishita.banerjee@mycollege.edu", "aiml", ["deep_learning"], 8, [90, 60, 90, 60, 90, 150, 120],
        known=["core_programming.python_basics", "aiml_python_data.python_programming", "aiml_python_data.numpy_scientific_python", "aiml_python_data.pandas_data_wrangling", "aiml_python_data.data_visualization", "aiml_math_statistics.linear_algebra_core", "aiml_math_statistics.calculus_single", "aiml_math_statistics.probability_basics", "aiml_classical_ml.ml_fundamentals", "aiml_classical_ml.linear_regression"],
        follow=0.75, skill=0.58, written="weak", practical=0.55, replan=True, buddy="cat", reflect=0.7,
        moods=[2, 3, 1, 2, 3], formats=["all_yt"],
        notes=["Backprop is confusing.", "Too tired after classes.", "Ananya's explanation in the circle helped.", "Skipped, exams."],
        chats=[
            (8, [
                "I was sure the gradient points to the minimum, but the check said I'm wrong?",
                "The gradient points the way the function increases fastest, so it points away from the minimum. Gradient descent steps in the opposite direction, minus the gradient times the learning rate. That's why the update is w = w - lr * grad.",
                "Oh. So the minus sign is the whole point.",
                "Exactly. When you answer 'certain' and it's wrong, Mastery shows it as a misconception; a written answer on the topic that passes clears it.",
            ]),
            (2, [
                "I feel like I'm too slow compared to everyone.",
                "You've kept going with exams in between, and your skill-check answers on NumPy and calculus were solid. The plan was rebuilt for your pace, so being 'behind' isn't a thing anymore: what's on today is what fits. Would a shorter session on weekdays help?",
                "Maybe 60 minutes on weekdays.",
                "I can set that. Your finish date would move by about a week. Want to see it first?",
            ]),
        ],
        calendar=[(2, "Study with Ananya", 16 * 60, 60, "event"), (4, "Dance practice", 18 * 60, 90, "event")],
    ),
    Student(
        "arjun.nair@mycollege.edu", "aiml", ["data_science"], 10, [60, 60, 60, 60, 60, 120, 90],
        follow=0.85, skill=0.62, written="middle", practical=0.65, days=3, buddy="dragon", formats=["all_yt", "all_nb"],
        notes=["Set up Python and Jupyter.", "Linear algebra refresher."],
        chats=[
            (2, [
                "I'm a first year in chemical. Can I really do data science?",
                "Yes. Your roadmap starts from Python and the maths you already have from school and first-year courses, and builds up to statistics, pandas and A/B testing. Chemical engineers use the same tools for process data, so it pays off in your own field too.",
            ]),
        ],
        calendar=[(1, "Python lab", 14 * 60, 120, "event")],
    ),
    Student(
        "zoya.khan@mycollege.edu", "aiml", ["nlp"], 5, [120, 120, 120, 120, 90, 180, 180],
        pause=False,
        known=["aiml_python_data.", "aiml_math_statistics.", "aiml_classical_ml.ml_fundamentals", "aiml_classical_ml.linear_regression", "aiml_classical_ml.gradient_descent", "aiml_classical_ml.logistic_regression", "aiml_classical_ml.model_evaluation_selection", "aiml_classical_ml.regularization"],
        follow=0.83, skill=0.78, written="middle", practical=0.78, buddy="penguin", formats=["all_vid", "all_nb"],
        notes=["Word embeddings notebook was great.", "Transformers next, excited.", "Tired but did the check.", ""],
        chats=[
            (10, [
                "Why do we need positional encodings in transformers?",
                "Attention by itself treats the input as a set: swap two words and every attention score is the same. Positional encodings add information about order to each token's vector, so 'dog bites man' and 'man bites dog' look different to the model.",
            ]),
            (3, [
                "Can you give me a harder question on attention to check myself?",
                "Here's one: in a single attention head, what happens to the output if you scale all the keys by 10? Think about the softmax before you answer.",
                "The scores get 10 times bigger so softmax becomes almost one-hot?",
                "Yes: the attention collapses onto the single highest-scoring token. That's also why scores are divided by the square root of the key dimension.",
            ]),
        ],
        calendar=[(2, "NLP reading group", 17 * 60, 60, "event"), (5, "Submit seminar slides", None, None, "task")],
    ),
]

# ---------------------------------------------------------------- the circles

# (author, hours ago, text, doubt topic or None, solved, replies [(author, text)])
Post = tuple[str, int, str, str | None, bool, list[tuple[str, str]]]


def E(name: str) -> str:
    return f"{name}@mycollege.edu"


CIRCLES: list[dict[str, Any]] = [
    {
        "name": "DSA before placements",
        "about": "Two problems a day and one mock a week until the placement season. We explain, not just paste code.",
        "goal": "career", "size": 5, "visibility": "open", "color": 0, "days": 13,
        "owner": E("kabir.singh"), "members": [E("diya.raghavan"), E("rohan.das"), E("meera.iyer")],
        "posts": [
            (E("kabir.singh"), 300, "Welcome in! Plan for this week: hashing and heaps. Post a doubt whenever you're stuck for more than 20 minutes.", None, False, []),
            (E("rohan.das"), 230, "Why is a lookup in a Python dict O(1) on average but O(n) in the worst case? What makes the worst case happen?",
             "sde_data_structures_and_algorithms.hashing_dictionaries", True, [
                (E("kabir.singh"), "Collisions. If many keys land in the same bucket, a lookup walks through all of them. A good hash and resizing keep buckets short, so on average it's constant."),
                (E("diya.raghavan"), "Python also resizes when the table is about two-thirds full, which is why inserts stay O(1) amortised."),
                (E("rohan.das"), "That makes sense now, thanks both!"),
            ]),
            (E("diya.raghavan"), 160, "Shared a sheet of 15 two-pointer problems in Links, sorted easy to hard.", None, False, []),
            (E("kabir.singh"), 100, "How do I tell when a problem needs DP instead of greedy? I keep picking greedy and failing a hidden test.",
             "sde_data_structures_and_algorithms.dynamic_programming", True, [
                (E("diya.raghavan"), "Find a counter-example to the greedy choice on a tiny input first. Coin change with 1, 3, 4 and amount 6 is the classic one."),
                (E("meera.iyer"), "And if the problem says 'minimum number of ways' or 'count the ways', it's almost always DP."),
            ]),
            (E("rohan.das"), 30, "Still stuck on memoisation for grid paths. My recursion works but times out at 15x15.",
             "sde_data_structures_and_algorithms.dynamic_programming", False, [
                (E("diya.raghavan"), "Are you caching on (row, col)? Paste your function signature and I'll take a look after class."),
            ]),
            (E("meera.iyer"), 6, "Mock interview on Saturday at 6? I can be the interviewer this time.", None, False, [
                (E("kabir.singh"), "I'm in."),
            ]),
        ],
        "links": [
            (E("diya.raghavan"), "Two-pointer problem sheet", "https://docs.google.com/spreadsheets/d/two-pointer-sheet", "revision", "sde_data_structures_and_algorithms.sorting_and_searching", "15 problems, easy to hard, with the pattern for each."),
            (E("kabir.singh"), "Big-O cheat sheet", "https://www.bigocheatsheet.com/", "notes", "sde_data_structures_and_algorithms.algorithm_efficiency", ""),
            (E("rohan.das"), "Graph algorithms, visualised", "https://visualgo.net/en/dfsbfs", "video", "sde_data_structures_and_algorithms.graph_traversal", "Step through BFS and DFS one node at a time."),
        ],
        "call": {
            "title": "Mock interview: hashing and heaps", "days_ago": 5, "minutes": 60, "by": E("kabir.singh"),
            "agenda": "Two 25-minute mocks, swap roles, then feedback.",
            "people": [E("kabir.singh"), E("diya.raghavan"), E("rohan.das")],
            "lines": [
                (E("kabir.singh"), "Okay Diya, first question: find the k most frequent elements in an array."),
                (E("diya.raghavan"), "I'd count with a hash map, then keep a min-heap of size k, so it's n log k overall."),
                (E("kabir.singh"), "Why a min-heap and not a max-heap?"),
                (E("diya.raghavan"), "With a min-heap of size k the smallest of the top k is on top, so I can pop it when something bigger comes in."),
                (E("rohan.das"), "Could you do it with bucket sort instead?"),
                (E("diya.raghavan"), "Yes, buckets by frequency give linear time. I'd mention it as the follow-up."),
            ],
            "summary": "Two mock interviews on hashing and heaps. Diya solved top-k frequent elements with a hash map and a size-k min-heap, then gave the bucket-sort follow-up. Rohan's mock on two-sum went well once he switched to a hash map.",
            "decisions": ["Mocks every Saturday at 6 pm, roles rotate.", "Each mock ends with one follow-up question."],
            "actions": [(E("rohan.das"), "Do three heap problems from the shared sheet", 3), (E("kabir.singh"), "Pick next week's mock questions", 5)],
            "topics": ["sde_data_structures_and_algorithms.hashing_dictionaries", "sde_data_structures_and_algorithms.heaps_priority_queues"],
        },
        "upcoming": {"title": "Mock interview: graphs", "in_days": 2, "hour": 18, "minutes": 60, "by": E("meera.iyer"), "agenda": "BFS, DFS and one shortest-path question."},
    },
    {
        "name": "ML from scratch",
        "about": "Learning machine learning properly: the maths, the code and the intuition. One notebook a week, explained to each other.",
        "goal": "both", "size": 6, "visibility": "open", "color": 2, "days": 12,
        "owner": E("ananya.krishnan"), "members": [E("aarav.mehta"), E("ishita.banerjee"), E("zoya.khan"), E("arjun.nair")],
        "posts": [
            (E("ananya.krishnan"), 280, "Hi all! Every Sunday one of us walks through a notebook. I'll start with gradient descent from scratch in NumPy.", None, False, []),
            (E("ishita.banerjee"), 200, "Why does the gradient descent update subtract the gradient? I thought the gradient points to the minimum.",
             "aiml_classical_ml.gradient_descent", True, [
                (E("ananya.krishnan"), "The gradient points uphill, the direction the loss grows fastest. We subtract it to go downhill. Picture standing on a slope: the gradient is the way up."),
                (E("zoya.khan"), "Try it on f(x) = x squared at x = 3: the gradient is 6, positive, and the minimum is to the left. So you step in the minus direction."),
                (E("ishita.banerjee"), "Oh that example makes it obvious. Thank you!"),
            ]),
            (E("aarav.mehta"), 120, "How do I choose lambda for ridge regression? I just tried 0.1 and it seemed fine.",
             "aiml_classical_ml.regularization", True, [
                (E("ananya.krishnan"), "Cross-validate over a log grid, like 0.001 to 100, and pick the value with the lowest validation error. 'Seemed fine' on training data tells you nothing about overfitting."),
            ]),
            (E("zoya.khan"), 70, "Shared the Illustrated Transformer in Links. Best explanation of attention I've found.", None, False, [
                (E("arjun.nair"), "Bookmarked for when I get there!"),
            ]),
            (E("arjun.nair"), 20, "First year here, just started. Is it okay to learn NumPy before I'm comfortable with Python?",
             "aiml_python_data.numpy_scientific_python", False, [
                (E("aarav.mehta"), "Get comfortable with lists and loops first, a week is enough. NumPy makes more sense once you've felt how slow loops are."),
            ]),
        ],
        "links": [
            (E("zoya.khan"), "The Illustrated Transformer", "https://jalammar.github.io/illustrated-transformer/", "notes", "aiml_deep_learning.attention_transformers", "Pictures of every step of attention."),
            (E("ananya.krishnan"), "Gradient descent from scratch (notebook)", "https://colab.research.google.com/drive/gd-from-scratch", "project", "aiml_classical_ml.gradient_descent", "Sunday walkthrough, with exercises at the end."),
            (E("ishita.banerjee"), "3Blue1Brown: backpropagation", "https://www.youtube.com/watch?v=Ilg3gGewQ5U", "video", "aiml_deep_learning.backpropagation_autodiff", ""),
        ],
        "call": {
            "title": "Sunday notebook: gradient descent", "days_ago": 3, "minutes": 75, "by": E("ananya.krishnan"),
            "agenda": "Ananya walks through gradient descent in NumPy; questions at the end.",
            "people": [E("ananya.krishnan"), E("aarav.mehta"), E("ishita.banerjee"), E("zoya.khan")],
            "lines": [
                (E("ananya.krishnan"), "So the update is w minus the learning rate times the gradient. Let's see what happens if the learning rate is too big."),
                (E("aarav.mehta"), "It's jumping back and forth across the minimum."),
                (E("ananya.krishnan"), "Right, it overshoots. Too small and it crawls. That's why we plot the loss per step."),
                (E("ishita.banerjee"), "Is that why my training loss went up last week?"),
                (E("zoya.khan"), "Probably. Try dividing your learning rate by ten and see if it settles."),
            ],
            "summary": "Ananya walked through gradient descent in NumPy: the update rule, and what too large or too small a learning rate does to the loss curve. Ishita's rising training loss is likely a learning rate that is too high.",
            "decisions": ["Next Sunday: Zoya presents word embeddings.", "Everyone plots the loss curve for their own notebook."],
            "actions": [(E("ishita.banerjee"), "Rerun last week's notebook with a learning rate ten times smaller", 2), (E("zoya.khan"), "Prepare the word embeddings notebook", 4)],
            "topics": ["aiml_classical_ml.gradient_descent", "aiml_classical_ml.linear_regression"],
        },
        "upcoming": {"title": "Sunday notebook: word embeddings", "in_days": 4, "hour": 11, "minutes": 75, "by": E("zoya.khan"), "agenda": "Zoya: word2vec intuition and a small embeddings notebook."},
    },
    {
        "name": "Markets and money",
        "about": "Corporate finance and investing for engineers. One company or concept a week, numbers first.",
        "goal": "career", "size": 4, "visibility": "open", "color": 4, "days": 10,
        "owner": E("vikram.patel"), "members": [E("aarav.mehta"), E("sana.qureshi")],
        "posts": [
            (E("vikram.patel"), 220, "This week: NPV and IRR. Bring one project decision from the news and we'll value it.", None, False, []),
            (E("aarav.mehta"), 150, "If a project's IRR is 18% and our cost of capital is 12%, do we always accept?",
             "cbf_corporate_finance.capital_budgeting_npv_irr", True, [
                (E("vikram.patel"), "For a single independent project with normal cash flows, yes: IRR above the cost of capital means NPV is positive. It gets tricky with mutually exclusive projects or cash flows that change sign more than once."),
            ]),
            (E("sana.qureshi"), 40, "I'm a first year, mostly here to learn. What should I read first?", None, False, [
                (E("vikram.patel"), "Start with time value of money: everything else builds on it. The Khan Academy link is a good first hour."),
            ]),
        ],
        "links": [
            (E("vikram.patel"), "Damodaran: valuation lectures", "https://pages.stern.nyu.edu/~adamodar/", "video", "cbf_corporate_finance.dcf_valuation_damodaran", "The source for DCF."),
            (E("vikram.patel"), "Time value of money (Khan Academy)", "https://www.khanacademy.org/economics-finance-domain/core-finance/interest-tutorial", "video", "cbf_corporate_finance.time_value_of_money", ""),
        ],
    },
    {
        "name": "Winter break sprint",
        "about": "Accountability for the break: post what you did each day, keep the streak going. Any goal welcome.",
        "goal": "both", "size": 5, "visibility": "private", "color": 1, "days": 8,
        "owner": E("meera.iyer"), "members": [E("zoya.khan"), E("rohan.das"), E("vikram.patel")],
        "invite": (E("arjun.nair"), E("zoya.khan")),
        "posts": [
            (E("meera.iyer"), 190, "Exams done! Rule: one line a day about what you learned. Miss two days and you owe the circle a summary.", None, False, []),
            (E("zoya.khan"), 140, "Day 1: word embeddings module and the notebook. 90 minutes.", None, False, [(E("meera.iyer"), "Nice start!")]),
            (E("vikram.patel"), 110, "Day 1: NPV vs IRR, finally get why they disagree.", None, False, []),
            (E("rohan.das"), 90, "Day 2: tried DP again. Didn't pass the check but understood memoisation better.", None, False, [
                (E("zoya.khan"), "Understanding it is the real win, the check will follow."),
            ]),
            (E("meera.iyer"), 26, "Day 4: shipped the portfolio site. Link in my profile!", None, False, [
                (E("vikram.patel"), "Looks great."), (E("rohan.das"), "Clean!"),
            ]),
        ],
        "links": [],
    },
]

# "Can help with" items, so Skill Exchange has pairs even where nobody has mastered a topic yet
SKILLS = [
    (E("kabir.singh"), "sde_data_structures_and_algorithms.hashing_dictionaries", "offer"),
    (E("kabir.singh"), "sde_data_structures_and_algorithms.dynamic_programming", "need"),
    (E("diya.raghavan"), "sde_data_structures_and_algorithms.graph_traversal", "offer"),
    (E("diya.raghavan"), "sde_data_structures_and_algorithms.dynamic_programming", "offer"),
    (E("rohan.das"), "sde_data_structures_and_algorithms.dynamic_programming", "need"),
    (E("rohan.das"), "sde_programming.recursion_and_functional_style", "need"),
    (E("meera.iyer"), "sde_web_development.html_css_javascript", "offer"),
    (E("meera.iyer"), "sde_systems_and_databases.databases_and_sql", "offer"),
    (E("ananya.krishnan"), "aiml_classical_ml.gradient_descent", "offer"),
    (E("ananya.krishnan"), "aiml_llm_apps_agents.rag_vector_search", "offer"),
    (E("ishita.banerjee"), "aiml_deep_learning.backpropagation_autodiff", "need"),
    (E("zoya.khan"), "aiml_nlp_llms.word_embeddings_lm", "offer"),
    (E("aarav.mehta"), "aiml_classical_ml.regularization", "need"),
    (E("arjun.nair"), "aiml_python_data.numpy_scientific_python", "need"),
    (E("vikram.patel"), "cbf_corporate_finance.capital_budgeting_npv_irr", "offer"),
    (E("sana.qureshi"), "chemical_process.material_balances", "need"),
]

REASONS_SKIPPED = ["time", "energy", "external", "other"]
REASONS_PARTIAL = ["difficulty", "time", "planning"]


# ---------------------------------------------------------------- helpers


def at(day: date, minute: int) -> datetime:
    return datetime.combine(day, time()) + timedelta(minutes=minute)


def event(db: Conn, uid: int, type_: str, payload: dict[str, Any], when: datetime, source: str) -> None:
    db.execute(
        "INSERT INTO learner_events (user_id, type, payload, at, source, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (uid, type_, Jsonb(payload), when, source, when),
    )


def entry_id(e: dict[str, Any]) -> str:
    return e.get("block_id") or e.get("module_id") or e.get("task_id") or e.get("unit_id") or (e.get("modules") or [""])[0]


def build_at(db: Conn, uid: int, day: date, reason: str, when: datetime) -> dict[str, Any]:
    """engine.build, on `day` instead of today, from the events up to then; saved with that time."""
    from api.roadmap.replan import diff, disruption

    profile = engine.engine_profile(db, uid)
    evs = [e for e in engine.events(db, uid) if str(e["at"])[:10] <= day.isoformat()]
    cur = engine.current_plan(db, uid)
    plan = build_plan(kb(), profile, evs, day, mode="full", version=(cur["version"] + 1) if cur else 1, previous=cur["plan"] if cur else None)
    if cur is not None:
        plan["changes"] = diff(kb(), cur["plan"], plan, build_state(kb(), profile, evs))
        plan["disruption"] = disruption(cur["plan"], plan, day)
    version = engine.save_plan(db, uid, plan, reason)
    db.execute("UPDATE plans SET created_at = %s WHERE user_id = %s AND version = %s", (when, uid, version))
    return plan


class Answerer:
    """Answers bank questions for one student: right with the student's chance, never the same question twice."""

    def __init__(self, db: Conn, uid: int, s: Student, rng: random.Random) -> None:
        self.db, self.uid, self.s, self.rng = db, uid, s, rng
        self.seen: set[str] = set()

    def mcqs(self, topic: str, n: int, context: str, when: datetime, skill: float | None = None) -> list[dict[str, Any]]:
        pool = [q for q in bank.topic_questions(topic, "mcq") if q.id not in self.seen]
        self.rng.shuffle(pool)
        out = []
        for k, q in enumerate(pool[:n]):
            self.seen.add(q.id)
            right = self.rng.random() < (skill if skill is not None else self.s.skill)
            key = bank.grade_mcq(q, q.options[0]["id"])["correct_option_id"]
            wrong = [o["id"] for o in q.options if o["id"] != key]
            option = key if right or not wrong else self.rng.choice(wrong)
            confidence = self.rng.choice([1, 2, 2]) if right else self.rng.choice([0, 1, 2]) if self.s.skill < 0.6 else self.rng.choice([0, 1])
            graded = answers.save_mcq(self.db, self.uid, q, option, context, (when + timedelta(minutes=k)).isoformat(), self.rng.randint(25_000, 95_000), confidence)
            out.append({"q": q, "option": option, "graded": graded})
        return out

    def written(self, topic: str, when: datetime, level: str | None = None) -> float | None:
        """One written answer: the item's example answer at the student's level (or `level`), marked against its guide."""
        pool = [q for q in bank.topic_questions(topic, "written") if q.marking and q.id not in self.seen]
        if not pool:
            return None
        q = self.rng.choice(pool)
        self.seen.add(q.id)
        examples = [e for e in q.marking.get("examples") or [] if not e.get("from_task")]
        level = level or (self.s.written if self.rng.random() < 0.75 else self.rng.choice(["strong", "middle", "weak"]))
        ex = next((e for e in examples if e.get("label") == level), None) or (examples[0] if examples else None)
        if ex is None:
            return None
        guide = q.marking
        reply = {
            "checks": [{"id": c, "found": True, "quote": ex["answer"]} for c in ex["found"]],
            "feedback": "Clear on the main idea." if ex["found"] else "The answer doesn't yet say how or why; look at the marking points.",
        }
        graded = llm.score_checks(guide, ex["answer"], reply)
        graded["marked"] = 2
        answers.save_written(self.db, self.uid, q, ex["answer"], graded, when.isoformat(), "checkpoint",
                             signals={"chars": len(ex["answer"]), "paste_share": 0.0, "cps": round(self.rng.uniform(2.5, 5.5), 2)})
        return graded["score"]

    def practical(self, topic: str, when: datetime, mean: float | None = None) -> float | None:
        """One hands-on submission, scored around the student's usual score (or `mean`)."""
        pool = [q for q in bank.topic_questions(topic, "practical") if q.id not in self.seen]
        if not pool:
            return None
        q = self.rng.choice(pool)
        self.seen.add(q.id)
        score = round(min(1.0, max(0.0, self.rng.gauss(self.s.practical if mean is None else mean, 0.12))), 2)
        tests = 10
        passed = round(score * tests)
        score = passed / tests
        result = {
            "report": {
                "total_marks": tests, "obtained_marks": passed, "percentage": 100.0 * score,
                "criteria": [
                    {"id": "visible", "label": "Sample tests", "max_marks": 3, "awarded_marks": min(3, passed), "status": "passed" if passed >= 3 else "partial"},
                    {"id": "hidden", "label": "Hidden tests", "max_marks": 7, "awarded_marks": max(0, passed - 3), "status": "passed" if passed == tests else "partial" if passed > 3 else "failed"},
                ],
            },
            "feedback": {"overall": "All tests pass." if passed == tests else "Some hidden tests fail: check the edge cases (empty input, ties, large values)."},
        }
        self.db.execute(
            "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, status, result, at, signals, language) "
            "VALUES (%s, %s, 'practical', %s, 'practice', %s, %s, %s, 'graded', %s, %s, %s, %s)",
            (self.uid, q.id, q.topic_id, "# submitted from the editor", answers.passes("practical", score), score, Jsonb(result), when, Jsonb({"runs": self.rng.randint(2, 9)}), (q.languages or [None])[0] if hasattr(q, "languages") else None),
        )
        return score


# ---------------------------------------------------------------- one student


def known_topics(known: list[str]) -> set[str]:
    """The topics a student's `known` list names (an id, or a prefix ending in "."), under today's ids. What was
    merged into a shared topic (docs/shared-skills.md) is followed there: "aiml_python_data." still covers the
    Python chapters that are now core_programming.python_basics, so a student who knows them isn't sent back."""
    named = lambda ident: any(ident == k or (k.endswith(".") and ident.startswith(k)) for k in known)  # noqa: E731

    def now(ident: str) -> str:
        while True:  # an old module id goes to its new module, then to that module's topic, then on to its merge
            topic = ".".join(kb().resolve(ident).split(".")[:2])
            if topic == ident:
                return topic
            ident = topic

    return {t for t in kb().topics if named(t)} | {now(old) for old in kb().aliases if named(old)}


def seed_student(db: Conn, ids: dict[str, int], s: Student, today: date) -> dict[str, Any]:
    uid = ids[s.email]
    rng = random.Random(s.email)
    start = today - timedelta(days=s.days)
    goal = T.make_id(kb(), s.domain, s.tracks)
    if goal not in kb().variants:
        sys.exit(f"{s.email}: goal {goal} is not in the catalogue")

    # onboarding: goal, date, minutes, preferences, consents, the skill check
    engine.update_settings(
        db, uid, goal_variant_id=goal, hard_date=today + timedelta(days=30 * s.months), mode="full",
        weekday_minutes=s.minutes, include_semester=False,
        exam_pause={"on": s.pause, "before": 7, "rest": s.rest, "ramp": s.ramp},
    )
    db.execute("UPDATE learner_settings SET learning_formats = %s WHERE user_id = %s", (s.formats, uid))
    for scope in ("memory", "proactive", "mood"):
        db.execute("INSERT INTO user_consents (user_id, scope, granted, updated_at) VALUES (%s, %s, true, %s) ON CONFLICT (user_id, scope) DO UPDATE SET granted = true", (uid, scope, at(start, 19 * 60)))
    db.execute("UPDATE users SET onboarded_at = %s, buddy = %s WHERE id = %s", (at(start, 19 * 60), s.buddy, uid))

    ans = Answerer(db, uid, s, rng)
    planned = sorted(T.topics(kb(), goal), key=lambda t: kb().topics[t].order)
    # what they say they know, one skill at a time (as a student works through the skill check), so what it shows
    # sits together on My Journey instead of taking turns between skills
    skills = list(dict.fromkeys(kb().topics[t].skill_id for t in planned))
    known = sorted((t for t in planned if t in known_topics(s.known)), key=lambda t: (skills.index(kb().topics[t].skill_id), kb().topics[t].order))
    # The skill check: three questions on every topic they say they know (where the bank has a quiz), and two on
    # others until three topics are asked, so every student starts with some evidence
    with_questions = [t for t in [*known, *planned] if bank.topic_questions(t, "mcq")]
    asked = list(dict.fromkeys([t for t in with_questions if t in known] + with_questions[:3]))
    sure = min(0.97, s.skill + 0.1)  # how often they are right on a topic they know
    clock = 19 * 60 + 2
    for topic in asked:
        mine = topic in known
        got = ans.mcqs(topic, 3 if mine else 2, "diagnostic", at(start, clock), skill=sure if mine else None)
        clock += len(got) or 1
        if got:
            right = sum(g["graded"]["correct"] for g in got)
            event(db, uid, "score", {"topic_id": topic, "score": round(right / len(got), 3), "source": "diagnostic"}, at(start, clock), "diagnostic")
    # ... then they prove what they say they know, the way the app asks for it: a short quiz, a written answer and,
    # where the goal needs level 3, a hands-on task. Nothing is skipped on their word ("claim"): the roadmap skips
    # what this evidence masters, and a topic it doesn't master stays on the roadmap, with Mastery saying why.
    variant = kb().variants[goal]
    for topic in [t for t in asked if t in known]:
        clock += len(ans.mcqs(topic, 3, "practice", at(start, clock), skill=sure)) or 1
        if ans.written(topic, at(start, clock), level="strong") is not None:
            clock += 2
        if (variant.required(kb().topics[topic]) or 0) >= 3 and ans.practical(topic, at(start, clock), mean=max(s.practical, 0.85)) is not None:
            clock += 5
    if clock >= 24 * 60 - 3:
        sys.exit(f"{s.email}: the onboarding evening runs past midnight ({clock // 60}:{clock % 60:02d}); ask fewer questions")

    onboarded = max(19 * 60 + 20, clock + 2)
    plan = build_at(db, uid, start, "First roadmap, from onboarding and the gap assessment", at(start, onboarded))
    state: dict[str, Any] = {"grace": {}, "repairs": {}, "marks": {}, "ratings": {}, "adjustments": [], "dismissal": "", "celebrated": [], "verified": {}}
    done_total = 0
    finished: set[str] = set()
    learned_topics: list[str] = []
    learned_week: dict[date, list[str]] = {}
    replan_day = start + timedelta(days=s.days // 2) if s.replan else None

    for n in range(s.days):
        day = start + timedelta(days=n)
        if day == replan_day:
            plan = build_at(db, uid, day, "Rescheduled: the activities you missed are spread over the coming days", at(day, 8 * 60))
            state["adjustments"].append({"id": f"seed-{day.isoformat()}", "kind": "move", "summary": "Missed activities moved to the coming days; the target date holds.", "at": at(day, 8 * 60).isoformat()})
        elif n > 0:
            # Home offers "Update my roadmap" when yesterday's evidence takes modules off it (a topic just mastered):
            # they accept it in the morning, so they don't go on studying a topic Mastery already shows as mastered
            evs = [e for e in engine.events(db, uid) if str(e["at"])[:10] < day.isoformat()]
            fresh = build_plan(kb(), engine.engine_profile(db, uid), evs, day, mode="full")
            if any(mid not in fresh["modules"] and mid not in finished for mid in plan["modules"]):
                plan = build_at(db, uid, day, "Updated with new evidence", at(day, 8 * 60))
        entries = next((d["entries"] for d in plan["days"] if d["date"] == day.isoformat()), [])
        exam = day <= date(2026, 11, 24) and day >= date(2026, 11, 9)
        follow = s.follow * (0.6 if exam else 1.0) * (0.85 if day.weekday() == 4 else 1.0)
        clock = 17 * 60 + rng.randint(0, 120)
        if day == start:  # the first evening's study comes after onboarding, never before the roadmap it follows
            clock = max(clock, onboarded + 10)
        did = 0
        reasons: dict[str, str] = {}
        shown_today: set[str] = set()  # topics a module check mastered this evening: the rest of them waits for the update
        goal_entries = [e for e in entries if e["kind"] in ("goal", "one_shot")]
        if not goal_entries and rng.random() < 0.35:
            # an exam day: nothing planned, a few practice questions on what they know
            pool = [t for t in learned_topics or with_questions[:3] if bank.topic_questions(t, "mcq")]
            if pool:
                topic = rng.choice(pool)
                got = ans.mcqs(topic, 3, "practice", at(day, 21 * 60))
                if got:
                    event(db, uid, "score", {"topic_id": topic, "score": round(sum(g["graded"]["correct"] for g in got) / len(got), 3), "source": "practice quiz"}, at(day, 21 * 60 + 5), "student")
        for e in goal_entries:
            r = rng.random()
            eid = entry_id(e)
            part, parts = (int(x) for x in (e.get("part") or "1/1").split("/"))
            if eid in finished or e.get("topic_id") in shown_today:
                continue
            if r >= follow:
                reasons[eid] = rng.choice(REASONS_PARTIAL if r < follow + 0.12 else REASONS_SKIPPED)
                continue
            topic = e.get("topic_id")
            members = e.get("modules") or [e.get("module_id")]
            spent = max(5, round(e["minutes"] * rng.uniform(0.75, 1.3)))
            if part == 1:
                event(db, uid, "started", {"module_id": members[0]}, at(day, clock), "student")
            clock += spent
            if part < parts:  # a module split over days: finished with its last part
                did += 1
                continue
            passed = True
            if members[0] and needs_check(members[0]) and topic:
                got = ans.mcqs(topic, 3, "checkpoint", at(day, clock))
                right = sum(g["graded"]["correct"] for g in got)
                total = len(got)
                written = ans.written(topic, at(day, clock + 4)) if rng.random() < 0.45 else None
                passed = total == 0 or right >= 2
                score = right / total if total else 1.0
                event(db, uid, "score", {"topic_id": topic, "score": round(score, 3), "source": "module check", "spent_minutes": 6}, at(day, clock + 8), "student")
                clock += 10
                if build_state(kb(), engine.engine_profile(db, uid), engine.events(db, uid)).status(topic) == "mastered":
                    shown_today.add(topic)
                if passed:
                    state["verified"][members[0]] = {"correct": right, "total": total, "at": at(day, clock).isoformat()}
                if written is not None and written < answers.WRITTEN_PASS:
                    state["ratings"].setdefault(eid, {"title": e["title"], "rating": "improve", "reason": "difficulty", "note": "The written question was harder than the module.", "at": at(day, clock).isoformat()})
            if not passed:
                reasons[eid] = "difficulty"
                continue
            for k, mid in enumerate(members):
                payload: dict[str, Any] = {"module_id": mid}
                if k == 0:
                    payload["spent_minutes"] = spent
                if e["kind"] == "one_shot":
                    payload |= {"form": "one_shot", "base_minutes": e["minutes"]}
                event(db, uid, "finished", payload, at(day, clock), "student")
            did += 1
            done_total += 1
            finished.update(members)
            if topic:
                learned_topics.append(topic)
                learned_week.setdefault(day - timedelta(days=day.weekday()), []).append(topic)
            # now and then a hands-on task on what was just learned
            if topic and rng.random() < 0.25:
                sc = ans.practical(topic, at(day, clock + 20))
                if sc is not None:
                    event(db, uid, "score", {"topic_id": topic, "score": sc, "source": "hands-on task", "spent_minutes": rng.randint(25, 45)}, at(day, clock + 50), "student")
                    clock += 50
            if rng.random() < 0.12:
                state["ratings"].setdefault(eid, {"title": e["title"], "rating": "helpful", "reason": "", "note": rng.choice(["", "The video was exactly the right length.", "Worked example helped a lot."]), "at": at(day, clock).isoformat()})

        # Saturday: the weekly check on the week's topics
        if day.weekday() == 5:
            monday = day - timedelta(days=5)
            for k, topic in enumerate(list(dict.fromkeys(learned_week.get(monday, [])))[:4]):
                got = ans.mcqs(topic, 2, "practice", at(day, 10 * 60 + 5 * k), skill=min(0.97, s.skill + 0.05))
                if not got:
                    continue
                right = sum(g["graded"]["correct"] for g in got)
                rows = [
                    {
                        "question_id": g["q"].id, "kind": "mcq", "prompt": bank.public(g["q"])["statement_md"] or g["q"].title, "options": bank.public(g["q"])["options"],
                        "chosen": g["option"], "answer": g["graded"]["correct_option_id"], "correct": g["graded"]["correct"], "why": g["graded"]["explanation"] or "",
                        "counted": g["graded"]["counted"], "score": 1.0 if g["graded"]["correct"] else 0.0,
                    }
                    for g in got
                ]
                db.execute(
                    "INSERT INTO weekly_checks (user_id, monday, topic_id, correct, total, answers, at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (uid, monday, topic, right, len(got), Jsonb(rows), at(day, 10 * 60 + 5 * k + 3)),
                )
                event(db, uid, "score", {"topic_id": topic, "score": round(right / len(got), 3), "source": "weekly check"}, at(day, 10 * 60 + 5 * k + 3), "student")

        # the evening check-in
        if goal_entries and rng.random() < s.reflect:
            mood = s.moods[n % len(s.moods)] - (1 if exam and s.moods[n % len(s.moods)] > 1 else 0)
            note = s.notes[n % len(s.notes)] if s.notes else ""
            if exam and not note:
                note = "Exam day."
            db.execute(
                "INSERT INTO check_ins (user_id, day, mood, note, reasons, done, total, at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (uid, day, mood, note, Jsonb(reasons), did, len(goal_entries), at(day, 22 * 60 + rng.randint(0, 50))),
            )

    # Home offers "Update my roadmap" when the evidence would take modules off it (a topic mastered in these two
    # weeks); they accepted it last night. So My Journey doesn't list work Mastery already shows as mastered
    fresh = build_plan(kb(), engine.engine_profile(db, uid), engine.events(db, uid), today, mode="full")
    if any(mid not in fresh["modules"] and mid not in finished for mid in plan["modules"]):
        build_at(db, uid, today, "Updated with new evidence", at(today - timedelta(days=1), 23 * 60 + 30))

    # Home's state: ratings, a grace day for a student who missed one, the reschedule note
    if s.replan:
        week = today - timedelta(days=today.weekday())
        miss = next((today - timedelta(days=k) for k in range(1, 7) if today - timedelta(days=k) >= week), None)
        if miss is not None:
            state["grace"][week.isoformat()] = miss.isoformat()
    db.execute("INSERT INTO dashboard_state (user_id, data) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET data = EXCLUDED.data", (uid, Jsonb(state)))

    # buddy conversations
    for days_ago, turns in s.chats:
        day = today - timedelta(days=days_ago)
        t0 = at(day, 20 * 60 + rng.randint(0, 90))
        sid = db.execute(
            "INSERT INTO chat_sessions (user_id, started_at, last_at, consolidated) VALUES (%s, %s, %s, true) RETURNING id",
            (uid, t0, t0 + timedelta(minutes=2 * len(turns))),
        ).fetchone()["id"]
        for k, text in enumerate(turns):
            db.execute(
                "INSERT INTO chat_messages (session_id, role, content, created_at) VALUES (%s, %s, %s, %s)",
                (sid, "user" if k % 2 == 0 else "assistant", text, t0 + timedelta(minutes=2 * k)),
            )

    # calendar
    for offset, title, start_min, minutes, kind in s.calendar:
        day = today + timedelta(days=offset)
        db.execute(
            "INSERT INTO calendar_items (user_id, kind, title, day, all_day, start_min, minutes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (uid, kind, title, day, start_min is None, start_min, minutes, at(today - timedelta(days=2), 21 * 60)),
        )
    return {"email": s.email, "goal": goal, "done": done_total, "answers": len(ans.seen)}


# ---------------------------------------------------------------- circles


def seed_circles(db: Conn, ids: dict[str, int]) -> None:
    now = datetime.now().replace(microsecond=0)
    for spec in CIRCLES:
        created = now - timedelta(days=spec["days"])
        cid = db.execute(
            "INSERT INTO circles (name, about, goal, size, visibility, color, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (spec["name"], spec["about"], spec["goal"], spec["size"], spec["visibility"], spec["color"], created),
        ).fetchone()["id"]
        for n, email in enumerate([spec["owner"], *spec["members"]]):
            db.execute(
                "INSERT INTO circle_members (circle_id, user_id, role, joined_at) VALUES (%s, %s, %s, %s)",
                (cid, ids[email], "owner" if n == 0 else "member", created + timedelta(hours=3 * n)),
            )
        if spec.get("invite"):
            who, by = spec["invite"]
            db.execute("INSERT INTO circle_invites (circle_id, user_id, invited_by) VALUES (%s, %s, %s)", (cid, ids[who], ids[by]))
        for author, hours, body, topic, solved, replies in spec["posts"]:
            t = now - timedelta(hours=hours)
            pid = db.execute(
                "INSERT INTO circle_posts (circle_id, author_id, body, doubt, topic, created_at, solved_at, solved_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (cid, ids[author], body, topic is not None, f"topic:{topic}" if topic else None, t, t + timedelta(hours=2) if solved else None, ids[author] if solved else None),
            ).fetchone()["id"]
            for k, (who, text) in enumerate(replies, start=1):
                db.execute(
                    "INSERT INTO circle_posts (circle_id, author_id, parent_id, body, created_at) VALUES (%s, %s, %s, %s, %s)",
                    (cid, ids[who], pid, text, t + timedelta(minutes=min(25 * k, hours * 60 - 1))),
                )
        for author, title, url, kind, topic, note in spec["links"]:
            db.execute(
                "INSERT INTO circle_links (circle_id, author_id, title, url, kind, topic, note, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (cid, ids[author], title, url, kind, f"topic:{topic}", note, created + timedelta(days=1)),
            )
        if call := spec.get("call"):
            seed_call(db, ids, cid, call, now)
        if up := spec.get("upcoming"):
            starts = datetime.combine(now.date() + timedelta(days=up["in_days"]), time(up["hour"]))
            db.execute(
                "INSERT INTO circle_sessions (circle_id, created_by, title, agenda, starts_at, minutes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (cid, ids[up["by"]], up["title"], up["agenda"], starts, up["minutes"], now - timedelta(days=1)),
            )
    for email, topic, side in SKILLS:
        db.execute("INSERT INTO circle_skill_overrides (user_id, item, side, action) VALUES (%s, %s, %s, 'add') ON CONFLICT DO NOTHING", (ids[email], f"topic:{topic}", side))


def seed_call(db: Conn, ids: dict[str, int], cid: int, call: dict[str, Any], now: datetime) -> None:
    """A finished video call: who came, the transcript lines, a chat message and the summary."""
    starts = datetime.combine(now.date() - timedelta(days=call["days_ago"]), time(18))
    ended = starts + timedelta(minutes=call["minutes"] - 5)
    sid = db.execute(
        "INSERT INTO circle_sessions (circle_id, created_by, title, agenda, starts_at, minutes, status, started_at, ended_at, created_at, updated_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, 'ended', %s, %s, %s, %s) RETURNING id",
        (cid, ids[call["by"]], call["title"], call["agenda"], starts, call["minutes"], starts, ended, starts - timedelta(days=2), ended),
    ).fetchone()["id"]
    for k, email in enumerate(call["people"]):
        joined = starts + timedelta(minutes=k)
        db.execute(
            "INSERT INTO circle_session_people (session_id, user_id, consent_transcript, joined_at, left_at, seconds_in_call) VALUES (%s, %s, true, %s, %s, %s)",
            (sid, ids[email], joined, ended, int((ended - joined).total_seconds())),
        )
    seq: dict[str, int] = {}
    for k, (email, text) in enumerate(call["lines"]):
        seq[email] = seq.get(email, -1) + 1
        start_ms = 60_000 * (2 + 3 * k)
        db.execute(
            "INSERT INTO circle_session_segments (session_id, user_id, client_seq, start_ms, end_ms, text, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (sid, ids[email], seq[email], start_ms, start_ms + 9_000, text, starts + timedelta(milliseconds=start_ms + 9_000)),
        )
    db.execute("INSERT INTO circle_session_messages (session_id, user_id, body, sent_at) VALUES (%s, %s, %s, %s)", (sid, ids[call["people"][-1]], "Sharing my screen in a sec", starts + timedelta(minutes=6)))
    names = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM users WHERE id = ANY(%s)", ([ids[e] for e in call["people"]],)).fetchall()}
    actions = [
        {"who": ids[who], "who_name": names.get(ids[who]), "what": what, "due": (now.date() - timedelta(days=call["days_ago"]) + timedelta(days=due)).isoformat(), "added_by": []}
        for who, what, due in call["actions"]
    ]
    topics = [{"key": f"topic:{t}", "label": kb().topics[t].name} for t in call["topics"]]
    db.execute(
        "INSERT INTO circle_session_summaries (session_id, state, summary_md, decisions, action_items, topics, transcribed, attended, model, created_at, updated_at) "
        "VALUES (%s, 'done', %s, %s, %s, %s, %s, %s, 'seed', %s, %s)",
        (sid, call["summary"], Jsonb(call["decisions"]), Jsonb(actions), Jsonb(topics), len(seq), len(call["people"]), ended, ended),
    )


# ---------------------------------------------------------------- main


def main(remove: bool) -> None:
    today = engine.base_today()
    with connect() as db:
        ids = {r["email"]: r["id"] for r in db.execute("SELECT id, email FROM users").fetchall()}
        version = db.execute("SELECT version_num FROM alembic_version").fetchone()["version_num"]
        if version < "0037":
            sys.exit(f"The database is at migration {version}: restart the api (it migrates to 0037) before seeding")
        missing = [s.email for s in STUDENTS if s.email not in ids]
        if missing:
            sys.exit(f"Seeded students missing: {', '.join(missing)}")
        names = [c["name"] for c in CIRCLES]
        db.execute("DELETE FROM circles WHERE name = ANY(%s)", (names,))
        for s in STUDENTS:
            reset_profile(db, ids[s.email])
        if remove:
            db.commit()
            print(f"reset {len(STUDENTS)} students and removed the sample circles")
            return
        for t in {t for c in CIRCLES for t in [*(p[3] for p in c["posts"] if p[3]), *(lk[4] for lk in c["links"]), *c.get("call", {}).get("topics", [])]} | {t for _, t, _ in SKILLS}:
            if t not in kb().topics:
                sys.exit(f"Unknown topic in the circle samples: {t}")
        with db.transaction():
            for s in STUDENTS:
                r = seed_student(db, ids, s, today)
                print(f"{r['email']:<32} {r['goal']:<40} {r['done']:>3} activities done, {r['answers']:>3} questions answered")
            seed_circles(db, ids)
            print(f"{len(CIRCLES)} circles, with posts, links, a call each where planned")
    for s in STUDENTS:
        redis_client.delete(f"circles:skills:{ids[s.email]}")


if __name__ == "__main__":
    main(remove="--remove" in sys.argv[1:])
