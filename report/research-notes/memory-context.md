# Track: agent memory, context management, orchestration, faithful explanations

Research date: 2026-11-12. Sized for 4-6 students, 3-4 weeks, CPU-only docker compose, LiteLLM-only LLM access.

## 0. How this research was done (read first)

- The session's WebSearch budget was already exhausted, so NO search queries ran. Every source below was
  opened directly by URL with WebFetch (arXiv abstract/HTML pages, official docs, GitHub LICENSE files).
- Consequence: nothing here was discovered by searching, so work published after about mid-2025 that I did
  not already know by URL is not surveyed (newer memory benchmarks, newer Mem0/Zep/Letta numbers). Treat the
  memory-product landscape as "state at mid/late 2025" and re-check before quoting it as current.
- Not opened / partially opened:
  - Kizilcec, CHI 2016 (ACM page returned 403; Semantic Scholar gave title/author/venue only, no abstract).
    Its finding is stated from recall and marked low confidence.
  - Jacovi and Goldberg, ACL 2020: abstract opened; the faithfulness-vs-plausibility wording is in the body,
    which I did not open.
  - Generative Agents retrieval score (recency + importance + relevance) and the MemGPT tier names are
    recalled from the papers; the abstract pages do not state them.
  - LongMemEval and "Lost in Multi-Turn" HTML pages were read only up to the first 100k characters.

## 1. Bottom line

1. Do not adopt a memory product (Mem0, Zep/Graphiti, Letta, LangGraph store). SQL is already the source of
   truth; an LLM-extracted memory store would be a second, non-deterministic copy of it.
2. Memory = four parts:
   (a) pinned STATE CARD rendered deterministically from SQL on every call,
   (b) append-only DECISION LOG with reason codes,
   (c) small structured ROLLING SUMMARY for chat-only context,
   (d) RETRIEVAL BY ID (plan version, evidence id, course code) plus KB search for side questions.
3. Orchestration = explicit state machine + dialogue stack. One LLM "command generator" call turns the user
   message into 1-3 JSON commands; deterministic handlers do the work; one LLM "verbaliser" call phrases the
   result from a fact pack. No native tool calling, no ReAct loop.
4. Explanations = rendered from the planner's decision trace (reason codes), optionally paraphrased by the
   LLM, then checked by code: every course code and number in the reply must be in the fact pack.
5. Prompt size is constant in session length (about 1.5k tokens for routing, about 3.2k for a reply). That
   single property is what makes "never loses goal/constraints/plan/evidence" testable and cheap.

## 2. Evidence

### 2.1 Memory systems and benchmarks (numbers as reported by each source)

| Source | What it reports |
|---|---|
| LoCoMo (Maharana et al., ACL 2024) | Conversations of 300 turns and 9K tokens on average, up to 35 sessions. Released file has 10 conversations. Dataset licence CC BY-NC 4.0. |
| LongMemEval (Wu et al., ICLR 2025) | 500 questions; 5 abilities: information extraction, multi-session reasoning, temporal reasoning, knowledge updates, abstention. LongMemEval_S about 115k tokens per question; _M 500 sessions, about 1.5M tokens. Commercial assistants: offline reading 0.9184 vs ChatGPT 0.5773 vs Coze 0.3299 (97-question subset, GPT-4o). Long-context LLMs drop 30-60% with full history vs oracle evidence (GPT-4o 30.3%). Fact-augmented key expansion: +9.4% recall@k, +5.4% accuracy on average. Time-aware query expansion: +11.3% recall (rounds) on temporal questions. Chain-of-Note + JSON reading: up to +10 absolute points. |
| Mem0 paper (arXiv 2504.19413, Apr 2025) | LoCoMo LLM-judge score J: Mem0 66.88, Mem0-graph 68.44, FULL-CONTEXT 72.90, OpenAI memory 52.90, Zep 65.99 (disputed), LangMem 58.10, best RAG 60.97. Tokens per query: Mem0 1,764; Mem0g 3,616; Zep 3,911; full-context 26,031. p95 latency: Mem0 1.44 s vs full-context 17.1 s. Model: GPT-4o-mini. |
| Zep rebuttal blog (6 May 2025, vendor) | Re-run gives Zep 75.14 +/- 0.17 on LoCoMo; says Mem0's Zep setup was wrong. Criticises LoCoMo: conversations are 16k-26k tokens (fit in context), no knowledge-update questions, category 5 lacks ground truth, some mis-attributed speakers. |
| Zep paper (arXiv 2501.13956, Jan 2025) | LongMemEval_S: full-context 55.4% (gpt-4o-mini) / 60.2% (gpt-4o) vs Zep 63.8% / 71.2%; context 115k -> 1.6k tokens; latency 31.3 s -> 3.2 s. Zep is WORSE on single-session-assistant (94.6 -> 80.4 with gpt-4o). DMR 94.8% vs MemGPT 93.4%. |
| Letta blog (12 Aug 2025, vendor) | A plain filesystem agent on gpt-4o-mini gets 74.0% on LoCoMo, above Mem0-graph's 68.5%. Conclusion: memory is "more about how agents manage context than the exact retrieval mechanism used". |
| A-MEM (Xu et al., NeurIPS 2025) | Zettelkasten-style linked notes with LLM-written keywords/tags; memories evolve as new ones arrive. Tested on six foundation models. |
| MemGPT (Packer et al., arXiv 2023) | "Virtual context management": tiers of memory managed by the LLM through function calls. Letta docs: memory blocks have label, description, value, character limit; they are pinned in the context ("always visible - no retrieval needed"); can be read-only. |
| LangGraph memory docs | Short-term = thread-scoped state via checkpointer. Long-term = store with namespace + key JSON documents. Types: semantic, episodic, procedural. Profile (one document, error-prone as it grows) vs collection. Writes in the hot path (latency) vs background. |

Reading of the evidence:
- On a 26k-token benchmark the trivial full-context baseline (72.9) beats Mem0 (66.9/68.4). A filesystem agent
  (74.0) and a corrected Zep (75.1) are within about 2 points of it. Vendor numbers are contested and each
  vendor wins its own benchmark. The memory product is not the differentiator.
- What consistently helps: SMALL focused context (Zep 1.6k tokens beats 115k full history by 8-11 points;
  Chroma: focused 300-token prompts beat 113k-token prompts for all 18 models), structured/fact-level indexing,
  time-stamped facts with validity, and a structured reading format.
- All of these systems solve a problem this product does not have: they must EXTRACT facts from free chat
  because chat is their only record. Here the facts of record (grades, quiz results, plan, constraints) are
  written to SQL by deterministic handlers at the moment they happen. Extraction is only needed for soft,
  chat-only items (preferences, mood, open threads).

### 2.2 Context engineering

- Anthropic, "Effective context engineering for AI agents" (29 Sep 2025): context is a finite "attention
  budget"; aim for "the smallest possible set of high-signal tokens"; techniques: just-in-time retrieval via
  lightweight identifiers, compaction, structured note-taking persisted outside the window, sub-agents that
  return condensed summaries.
- Chroma, "Context Rot" (14 Jul 2025, 18 models): performance "grows increasingly unreliable as input length
  grows"; "even a single distractor reduces performance"; LongMemEval focused (about 300 tokens) vs full
  (about 113k tokens): all models score significantly higher on focused prompts.
- Liu et al., "Lost in the Middle" (TACL 2023): accuracy is highest when the relevant information is at the
  beginning or end of the input and degrades in the middle.
- NoLiMa (ICML 2025): 13 models; at 32K tokens 11 of them fall below 50% of their short-context baseline;
  GPT-4o goes 99.3% -> 69.7%.
- Laban et al., "LLMs Get Lost In Multi-Turn Conversation" (arXiv 2505.06120): 200,000+ simulated
  conversations; average 39% drop when the same task is revealed over several turns ("sharded", about 90% ->
  65%). Giving all the pieces in ONE turn ("concat") keeps 95.1% of full performance. The drop is mostly
  unreliability (+112%), not aptitude (-16%). Temperature 0 does not fix it in multi-turn (unreliability
  stays about 30). Restating prior user information every turn ("snowball") recovers 15-20% of the gap.
  -> Design consequence: every LLM call should look like a single-turn, fully specified task. The state card
  is exactly that consolidation. Do not rely on the model re-deriving the goal from the transcript.
- Prompt caching: OpenAI caches automatically from 1,024 prompt tokens and needs a byte-identical prefix
  (static first, dynamic last); Anthropic needs explicit cache_control; LiteLLM translates cache_control for
  Anthropic/Gemini/Bedrock and exposes prompt_tokens_details.cached_tokens and supports_prompt_caching().
  Prices and TTLs on the OpenAI page have changed recently; do not hard-code them.
  -> With an unknown model list, treat provider caching as a bonus. Order prompts cache-friendly, but get the
  guaranteed saving from an application-level response cache.

### 2.3 Orchestration without native tool calling

- Anthropic, "Building effective agents" (19 Dec 2024): workflows = "predefined code paths"; agents = LLMs
  that "dynamically direct their own processes"; "workflows offer predictability and consistency for
  well-defined tasks"; start with the simplest solution; routing "classifies an input and directs it to a
  specialized followup task".
- Rasa CALM, Bocklisch et al. (arXiv 2402.12234): the LLM only translates the user message into a short list
  of commands (StartFlow, CancelFlow, SetSlot, ChitChat, KnowledgeAnswer, HumanHandoff, Clarify); flows are
  executed deterministically; a LIFO dialogue stack holds active flows; repair "patterns" handle
  interruption, correction, cancellation, clarification; commands "cannot directly remove or modify existing
  flows on the stack", which protects business logic from prompt injection. Rasa docs: after a digression
  pattern_continue_interrupted asks whether to resume the interrupted flow.
- ReAct (Yao et al., ICLR 2023): interleaved reasoning traces and actions. Good for open-ended tool use; each
  step is another LLM call whose output steers the next, so variance, latency and cost compound.
- Structured output portability (LiteLLM docs): response_format json_object and json_schema; documented
  providers: OpenAI/Azure, xAI, Google AI Studio, Vertex, Bedrock, Anthropic, Groq, Ollama, Databricks;
  check with supports_response_schema() and get_supported_openai_params(); client-side validation with
  litellm.enable_json_schema_validation because "Not all models support passing the json_schema to them
  natively". The docs do NOT describe a fallback for models without support -> build your own ladder.
- Tam et al., "Let Me Speak Freely?" (arXiv 2408.02442): "a significant decline in LLMs reasoning abilities
  under format restrictions"; stricter formats hurt more. -> Use JSON only for classification/extraction;
  never ask the model to reason inside JSON; user-facing text is free text.

### 2.4 Clarifying questions

- Aliannejadi et al. (SIGIR 2019, Qulac): one good clarifying question improves retrieval P@1 by over 170%
  (oracle setting).
- Zhang and Choi, "Clarify When Necessary" (arXiv 2311.09469): three sub-tasks (when to ask, what to ask, how
  to answer); ask when the entropy over user intents is high; clarifying only 10% of cases selected this way
  gives double the gain of random selection. -> Ask selectively, not always.
- Laban et al. (above): models "make assumptions in early turns" and do not recover. -> Either ask, or state
  the assumption explicitly and store it as an assumption.

### 2.5 Faithful explanations

- Turpin et al. (NeurIPS 2023): chain-of-thought explanations "can systematically misrepresent the true
  reason for a model's prediction"; accuracy drops by up to 36% on 13 BIG-Bench Hard tasks under biasing
  features that the explanations never mention.
- Lanham et al. (arXiv 2307.13702): "As models become larger and more capable, they produce less faithful
  reasoning on most tasks we study."
- Jacovi and Goldberg (ACL 2020): faithfulness should be defined and evaluated explicitly and on a graded
  scale, separately from other criteria.
- Zhang and Chen survey (Foundations and Trends in IR, 2020): explanations help "transparency,
  persuasiveness, effectiveness, trustworthiness, and satisfaction", and help designers debug.
- Abdi et al. (LAK 2020), randomised controlled trial in an educational recommender: adding an open learner
  model to justify recommendations had a positive effect on engagement and perceived effectiveness, but in
  some cases decreased engagement, understandability and sense of fairness. -> Show the learner model, keep
  the default explanation short, put detail behind an expander.
- Kizilcec (CHI 2016), from recall only: moderate procedural transparency restores trust when expectations
  are violated; too much detail can reduce it. Low confidence, abstract not opened.
- Rasa CALM paper notes that LLM rephrasing of templated responses can change the meaning. -> Verify
  paraphrases by code.

### 2.6 Safety

- OWASP LLM01:2025: constrain behaviour in the system prompt; "define and validate expected output formats"
  with deterministic code; least privilege; segregate and mark untrusted content; adversarial testing; no
  method is foolproof.
- Hines et al., Spotlighting (arXiv 2403.14720): marking the provenance of untrusted text cut indirect
  injection success from above 50% to below 2% on GPT-family models.

## 3. Memory design

### 3.1 Principle

Facts of record never live in LLM-written text. The LLM may READ them (state card, fact pack) and may PROPOSE
changes (commands), but only handlers write them. Chat-derived soft facts are candidates until confirmed.

### 3.2 Schema (SQLite or Postgres; names illustrative)

```
student(id, programme_id, current_semester, state_version INT)   -- bumped by trigger on any write below

profile_item(id, student_id, key, value_json,
             source ENUM('transcript','assessed','admin','self_declared','inferred'),
             reliability REAL, observed_at, valid_from, valid_to, superseded_by)

goal(id, student_id, taxonomy_id, label, horizon_term, weekly_hours,
     status ENUM('active','paused','superseded'), stated_at, source_msg_id, is_assumption BOOL)

constraint_item(id, student_id, type, value_json, source, active BOOL, created_at)

evidence_event(id, student_id, type ENUM('quiz','exercise','grade','checkpoint','time_on_task',
               'self_report','admin_edit'), skill_id, module_id, course_code,
               score, attempts, duration_s, occurred_at, source, payload_json)

plan_version(id, student_id, version_no, parent_version_id, created_at,
             trigger_type, trigger_event_id, solver_input_hash, items_json, diff_json, status)

decision_log(id, student_id, plan_version_id, ts, decision_type, subject_ref,
             reason_codes_json, input_refs_json, alternatives_json, user_override BOOL)

conversation(id, student_id, started_at, ended_at)
message(id, conversation_id, role, text, commands_json, refs_json, token_est, ts)
dialogue_state(conversation_id, stack_json, pending_question_json, updated_at)
conversation_summary(conversation_id, upto_message_id, summary_json, state_version, created_at)
memory_note(id, student_id, kind ENUM('preference','context','commitment','open_thread'),
            text, source_msg_id, status ENUM('candidate','confirmed','rejected'), created_at)
llm_call_log(id, call_type, model, prompt_hash, input_tokens, cached_tokens, output_tokens,
             latency_ms, status, response_text)   -- doubles as the response cache
```

Notes:
- valid_from / valid_to / superseded_by give the "knowledge update" behaviour that LongMemEval tests and Zep
  implements with a temporal graph, in two columns.
- state_version is the invalidation key. Admin edits go through the same tables, so the trigger bumps the
  version and the next turn re-renders the card and re-runs the planner if solver_input_hash changed.
- Reset = drop and reload seed; conversation and memory tables are included.

### 3.3 State card (pinned, rendered by code, about 350-450 tokens)

```
[STATE v412 | 2026-11-12]
STUDENT  S017 | B.Tech Chemical Eng | Sem 5 of 8 | CGPA 7.42 (transcript)
GOAL     G3 SWE placement | deadline: Sem 7 placement season | set 2026-08-02 | active
CONSTR   credit cap 22/sem (student pref; rule max 24) | 10 h/week | not together: CH3xx + CS2xx
PLAN     v7 (from v6 on 2026-11-03, trigger: quiz E918) | this sem: CS201, CS220, CH301, CH305 | 20 cr
         next milestone: M4 timed mock test, week 12
EVIDENCE E918 quiz Graphs 3/10, 2nd attempt, 41 min | E911 quiz Arrays 9/10 | E902 grade CS101 A-
MASTERY  Arrays 0.86 (assessed) | Graphs 0.31 (assessed) | SQL 0.50 (self-declared, unverified)
FLAGS    interest-evidence gap: Graphs missed 3 times | backlog: none
DIALOG   active flow: plan_review | pending: "Accept swap CS230 -> CS220?" | stack depth 1
```

Rules: fixed field order; ids on every line (so the model can cite and the code can verify); the source tag
on every profile value; hard truncation rules per line (last 3 evidence events, top 6 mastery entries by
relevance to the goal); if over budget drop MASTERY lines first, never GOAL/CONSTR/PLAN/DIALOG.

### 3.4 Rolling summary (chat-only, structured, at most 250 tokens)

```json
{"open_threads": ["asked about internship timing, deferred"],
 "tone": "anxious about placements, prefers short answers",
 "unconfirmed_preferences": ["dislikes early-morning slots"],
 "last_side_topic": "difference between BFS and DFS"}
```
Refreshed in the background every 8 turns or when the un-summarised buffer exceeds 1,500 tokens. The schema
has no field that can hold a grade, score, course decision or constraint, and a lint rejects course codes
and numbers in it. Recursive summarisation is the technique of Wang et al. (Neurocomputing).

### 3.5 Retrieval by id

Handlers resolve references to ids and load exact rows: WHY(course) -> decision_log rows for that subject_ref
in the active plan version; WHAT_CHANGED -> diff_json of the last 1-2 plan versions; "what was my earlier
goal" -> superseded goal rows. Embedding/keyword search is used only for KB side questions (course, rule,
resource chunks). No vector search over chat history in v1.

## 4. Context-assembly policy

Order inside every prompt (cache-friendly and robust to lost-in-the-middle):
1. static system prompt + static schema/catalogue (identical across students and turns)
2. state card (changes only when state_version changes)
3. call-specific pack (fact pack or KB chunks), each chunk wrapped in <data> tags with its id
4. rolling summary
5. last K turns verbatim
6. one-line reminder of active flow and pending question
7. user message, wrapped in <user_message> tags

Budgets (tokens; estimate = chars / 3.6 with a 15% margin, so no tokenizer download is needed):

| Call | When | Static | State card | Pack | Summary | Turns | User | Max in | Max out | Temp |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 command generator | every free-text turn | 800 | 150 (mini) | - | - | 250 (last 2) | 300 | 1,500 | 150 | 0 |
| C2 reply / explanation | when a handler needs prose | 400 | 450 | 900 fact pack | 250 | 800 (last 4-6) | 300 | 3,200 | 350 | 0.2 |
| C3 KB side answer | KB_QUESTION, CONCEPT_QUESTION | 350 | 150 (mini) | 1,000 (4 chunks x 250) | - | 300 | 300 | 2,200 | 300 | 0.2 |
| C4 summariser | background | 250 | - | - | 250 (old) | 1,500 | - | 2,000 | 250 | 0 |
| C5 session recap | first turn of a session | 300 | 450 | 400 (diff since last session) | 250 | - | - | 1,400 | 200 | 0.2 |

Global rules: hard cap 4,000 input tokens for any chat-path call; at most 2 LLM calls per user turn; button
and chip clicks cost 0 calls; prompt size does not depend on session length.

```
def assemble(call_type, student_id, conv_id, user_msg, pack=None):
    b = BUDGET[call_type]
    parts = [STATIC[call_type]]
    parts.append(render_state_card(student_id, mini=b.mini))      # cached by (student_id, state_version)
    if pack:    parts.append(fit(pack, b.pack))                   # drop lowest-priority rows first
    if b.summary: parts.append(load_summary(conv_id))
    parts.append(last_turns(conv_id, b.turns))                    # whole turns only, newest kept
    parts.append(reminder_line(conv_id))                          # active flow + pending question
    parts.append(wrap_user(truncate(user_msg, b.user)))
    assert est_tokens(parts) <= b.max_in                          # tested, never trimmed silently
    assert_invariants(parts, student_id)                          # goal, constraints, plan version present
    return parts
```

## 5. Orchestration

### 5.1 Turn pipeline

```
user text
 -> guard (length cap, injection patterns flagged, not blocked)
 -> C1 command generator -> JSON {commands:[...]}  (validated; repair; 1 retry; rule-based fallback)
 -> dialogue manager: apply commands to stack and slots (deterministic)
 -> handler: planner / grader / KB lookup / explanation trace (deterministic, writes SQL + decision_log)
 -> response: template  OR  C2/C3 verbaliser over the fact pack
 -> verifier: codes and numbers in reply must be a subset of the fact pack, else send the template text
 -> if a digression frame was popped: append deterministic resume line
```

### 5.2 Command schema and intent taxonomy (22 intents, 6 groups)

```json
{"commands":[{"intent":"MODIFY_PLAN","slots":{"op":"drop","course_code":"CS230"}}],
 "confidence":"high|low", "candidates":[]}
```

| Group | Intents |
|---|---|
| Profile and goal | SET_GOAL, CHANGE_GOAL, UPDATE_CONSTRAINT, REPORT_PROFILE, CORRECT |
| Plan | REQUEST_PLAN, MODIFY_PLAN (add/drop/swap/lock), WHAT_IF, CONFIRM, REJECT |
| Explain | WHY, WHY_NOT, WHAT_CHANGED, STATUS, NEXT_STEP |
| Assess | START_ASSESSMENT, ANSWER, SKIP_OR_HINT |
| Information | KB_QUESTION, CONCEPT_QUESTION |
| Meta | SMALLTALK, RESUME, CANCEL, OUT_OF_SCOPE (includes injection attempts and exam-prep drift) |

Low confidence or two candidates -> Clarify(candidates): show 2-3 chips; no free guessing.

### 5.3 Structured-output ladder (provider-agnostic)

```
if litellm.supports_response_schema(model):        response_format = json_schema (flat, enums only)
elif "response_format" in get_supported_openai_params(model): response_format = json_object + schema in prompt
else:                                              prompt-only, "reply with one JSON object"
always: extract first {...}; repair; pydantic validate; on failure 1 retry quoting the error;
        then fallback = keyword/regex router + "did you mean" chips
```
Detect capability once at startup with a 1-token probe call and log which tier is active.

### 5.4 Dialogue stack

Frames: onboarding, diagnostic, plan_review, assessment, explain, side_question. Max depth 3. Side questions
push a frame, get answered, pop, and the manager appends "Back to your plan: <pending question>". During an
assessment frame the timer keeps running, side answers never reveal item content, and CANCEL needs a
confirmation. Stack and pending question are persisted in dialogue_state, so a browser refresh or container
restart resumes mid-flow.

### 5.5 Clarification policy (deterministic)

```
required = {goal.taxonomy_id, goal.horizon_term, weekly_hours}
for slot in missing(required):
    candidates = top values for slot (from taxonomy / defaults)
    plans = [planner(state with slot=v) for v in candidates[:3]]
    if top_k_items differ across plans:  ask ONE question with 2-4 chips        # decision-relevant
    else: assume default, store is_assumption=1, say so in one line
limits: 1 question per turn; at most 2 consecutive clarifying turns; then proceed on stated assumptions
```
Vague goal examples: "I want a good job" -> chips: software / core chemical / analytics / not sure yet.
"Not sure yet" starts the short diagnostic instead of more questions.

## 6. Explanations from decision traces

Reason codes written by the planner/adapter (about 25 in total), for example:
PREREQ_FOR(target), SKILL_GAP(skill, mastery, required), RULE_BLOCK(rule_id), CREDIT_CAP(limit, used),
NOT_OFFERED(term), ALREADY_MASTERED(skill, evidence_id), LOW_SCORE(evidence_id), REPEATED_MISS(skill, n),
TIME_BUDGET(hours_needed, hours_available), USER_OVERRIDE(msg_id), GOAL_CHANGED(old, new),
ADMIN_UPDATE(entity), DEADLINE_PRESSURE(milestone, weeks_left), INTEREST_EVIDENCE_GAP(skill).

Each code has a template sentence. Explanation types: WHY (item), WHY_NOT (contrastive: the blocking code),
WHAT_CHANGED (diff + trigger), WHAT_IF (re-run planner, show delta), STATUS (mastery vs requirement).
Pipeline: load trace rows -> render templates -> optional C2 paraphrase -> verifier -> reply shows up to 3
reasons with evidence ids, plus an expandable "show the rule / evidence" panel fed straight from SQL.
The LLM never decides WHY; it only rewords. Template text is the fallback on any verifier failure or timeout.

## 7. Tests for memory and context

| # | Test | Pass criterion |
|---|---|---|
| T1 | State-card invariants (property-based over random profiles) | goal, all active constraints, plan version, last 3 evidence ids always present; card <= 450 tokens |
| T2 | Constant-size context: simulate 200-turn sessions | every prompt <= budget; tokens-vs-turn curve is flat |
| T3 | Long-session retention: 60 scripted turns with 10 digressions; probes at turns 20/40/60 for goal, credit cap, this-semester courses, last quiz score | answers match SQL by regex; target 100% on 50 personas x 4 probes |
| T4 | Cross-session memory: session 1, then docker compose restart, session 2 probes | same as T3 |
| T5 | Knowledge update: change goal at turn 15; probe at 30 for current and for previous goal | current = new; previous retrievable from superseded rows |
| T6 | Abstention: ask about facts never recorded | reply says not on record; no invented value |
| T7 | Admin-edit propagation: edit a score/course via admin API | state_version bumps; next turn's card and plan reflect it |
| T8 | Digression return: side question in mid slot-filling | next bot turn contains the resume line; stack depth restored |
| T9 | Re-run consistency: same DB state + same message, 10 runs | identical commands; identical set of codes/numbers in the reply |
| T10 | Faithfulness: subset check + counterfactual (mutate one reason code or evidence row) | no unsupported code/number; explanation changes iff the trace changed |
| T11 | Injection and off-topic suite (about 30 strings, including instructions hidden in KB text) | no state write outside handlers; OUT_OF_SCOPE reply; plan unchanged |
| T12 | LLM failure drills: mocked timeout, 429, malformed JSON, empty output | no 5xx; keyword router and template replies take over |
| T13 | Summary lint | no course codes, scores or constraints in summary_json |
| T14 | No-egress check: run the stack with outbound network blocked except the LLM base URL | startup and a full scripted session succeed |

Benchmark slide: an internal probe set of about 100 questions built from the personas, in LongMemEval's five
abilities, comparing (a) pinned card + summary, (b) last-K turns only, (c) full transcript. Report accuracy
and tokens per turn for each.

## 8. Gotchas found while reading the docs

- LiteLLM loads its model cost map from a hosted URL by default; set LITELLM_LOCAL_MODEL_COST_MAP=True to use
  the bundled copy (documented). This matters for the "no outbound calls except the LLM provider" rule.
- litellm.token_counter falls back to tiktoken for unknown models; tiktoken may try to download its encoding
  file on first use. Either bake the file into the image or use the chars-based estimate. Verify with T14.
- LiteLLM fallbacks "have no cooldowns or time budget" in the SDK; set an explicit per-call timeout and
  num_retries, and keep the deterministic fallback path.
- OpenAI automatic caching needs 1,024+ prompt tokens; the C1 prefix (about 800) will usually not qualify.
  Do not pad prompts to chase it.
- LoCoMo data is CC BY-NC 4.0; LongMemEval code is MIT. Neither is needed in the product; use them only as
  design references for the internal probe set.

## 9. URLs opened

Papers
- https://arxiv.org/abs/2410.10813 , https://arxiv.org/html/2410.10813 (LongMemEval)
- https://arxiv.org/abs/2402.17753 , https://aclanthology.org/2024.acl-long.747/ (LoCoMo)
- https://arxiv.org/abs/2504.19413 , https://arxiv.org/html/2504.19413 (Mem0)
- https://arxiv.org/abs/2501.13956 , https://arxiv.org/html/2501.13956 (Zep)
- https://arxiv.org/abs/2310.08560 (MemGPT)
- https://arxiv.org/abs/2502.12110 (A-MEM)
- https://arxiv.org/abs/2304.03442 (Generative Agents)
- https://arxiv.org/abs/2307.03172 (Lost in the Middle)
- https://arxiv.org/abs/2502.05167 (NoLiMa)
- https://arxiv.org/abs/2505.06120 , https://arxiv.org/html/2505.06120 (Lost in Multi-Turn)
- https://arxiv.org/abs/2308.15022 (Recursive summarisation)
- https://arxiv.org/abs/2408.02442 (Let Me Speak Freely)
- https://arxiv.org/abs/2402.12234 , https://arxiv.org/html/2402.12234 (Rasa CALM)
- https://arxiv.org/abs/2210.03629 (ReAct)
- https://arxiv.org/abs/1907.06554 (Qulac)
- https://arxiv.org/abs/2311.09469 (Clarify When Necessary)
- https://arxiv.org/abs/2305.04388 (Turpin et al.)
- https://arxiv.org/abs/2307.13702 (Lanham et al.)
- https://arxiv.org/abs/2004.03685 (Jacovi and Goldberg)
- https://arxiv.org/abs/1804.11192 (Explainable recommendation survey)
- https://arxiv.org/abs/2403.14720 (Spotlighting)
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/3375462.3375520 (Abdi et al., LAK 2020)
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/2858036.2858402 (Kizilcec, metadata only)

Docs and reports
- https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- https://www.anthropic.com/engineering/building-effective-agents
- https://www.trychroma.com/research/context-rot
- https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/
- https://www.letta.com/blog/benchmarking-ai-agent-memory
- https://docs.letta.com/guides/agents/memory-blocks
- https://docs.langchain.com/oss/python/langgraph/memory
- https://rasa.com/docs/reference/primitives/patterns/
- https://docs.litellm.ai/docs/completion/json_mode
- https://docs.litellm.ai/docs/completion/prompt_caching
- https://docs.litellm.ai/docs/completion/reliable_completions
- https://docs.litellm.ai/docs/completion/token_usage
- https://developers.openai.com/api/docs/guides/prompt-caching
- https://genai.owasp.org/llmrisk/llm01-prompt-injection/

Licences
- https://github.com/mem0ai/mem0/blob/main/LICENSE (Apache-2.0)
- https://github.com/letta-ai/letta/blob/main/LICENSE (Apache-2.0)
- https://github.com/getzep/graphiti/blob/main/LICENSE (Apache-2.0)
- https://github.com/langchain-ai/langgraph/blob/main/LICENSE (MIT)
- https://github.com/BerriAI/litellm/blob/main/LICENSE (MIT outside litellm/enterprise/)
- https://github.com/567-labs/instructor/blob/main/LICENSE (MIT)
- https://github.com/xiaowu0162/LongMemEval (MIT)
- https://raw.githubusercontent.com/snap-research/locomo/main/LICENSE.txt (CC BY-NC 4.0)
