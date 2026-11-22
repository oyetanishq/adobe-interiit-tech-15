# Track: Chat-first product UX - pages, plan and mastery visualisation, explanation patterns

Research date: 2026-11-12. Sized for 4-6 students, 3-4 weeks, docker compose, no GPU, no CDN, no outbound calls except the LLM.

## 0. Method and limits (read first)

- The session's WebSearch budget was already exhausted when this track started, so NO keyword searches were run. Every source below was located by a known URL / DOI and opened directly (publisher page, arXiv, LICENSE file, official docs, or bibliographic metadata records from Semantic Scholar / OpenAlex / Crossref looked up by DOI).
- Could NOT open: ACM Digital Library full text (HTTP 403), SpringerLink article pages (cookie redirect loop), assistant-ui old URL /docs/guides/tool-ui (404, page moved to /docs/tools/tool-ui.md).
- Metadata confirmed but abstract NOT available (results therefore not verified, do not cite a result from them): Long and Aleven 2017 (UMUAI 27(1) 55-88), Hooshyar et al. 2020 (Computers and Education 154:103878), Kerly, Ellis, Bull 2008 (Knowledge-Based Systems 21(3) 238-246, CALMsystem), Tintarev and Masthoff 2012 (UMUAI 22(4-5) 399-439).
- Not verified at all this session (design judgement only): literature on the "I don't know" answer option, certainty-based marking, radar-chart versus skill-meter comparisons, and the claim that skill meters are the most common OLM visualisation (the SMILI abstract does not say it).
- Fast-moving items to re-check before pinning versions: assistant-ui API (docs now show `defineToolkit` + `Tools({ toolkit })`; the older `makeAssistantToolUI` name is not on the current page), AI SDK UI stream protocol version header.

## 1. Decisions at a glance

| Decision | Pick | Runner-up and why it lost |
|---|---|---|
| Interaction model | Chat + persistent side canvas ("Buddy + Board"); assistant turns carry typed UI blocks rendered from a fixed component registry; data in blocks comes from the deterministic engine | LLM-generated UI (free-form generative UI): inconsistent screens, non-deterministic, harder to test; NN/g warns "Constantly changing UIs will cause usability problems" |
| Frontend stack | React + Vite static bundle, Tailwind + shadcn/ui (MIT), assistant-ui (MIT) with ExternalStoreRuntime over own FastAPI SSE, @xyflow/react (MIT) + dagre for the graph, CSS skill meters, lucide icons (ISC), system font stack | Vercel AI SDK UI `useChat` alone (Apache-2.0): works with a Python backend but gives a hook, not chat components, and ties you to its stream protocol. CopilotKit (MIT): heavier runtime model. chatscope (MIT): no tool/card concept, copyright line 2020-2022. Chainlit (Apache-2.0): fast for chat, awkward for multi-page plan/admin views |
| Goal storage | First-class `goal` object (and `constraints`), edited by chat through a propose-confirm card and directly in the Goal bar; versioned | Goal only in chat history / LLM summary: lost on context compaction, not admin-editable, not diffable, not deterministic |
| Onboarding | Hybrid: structured quick-start cards inside chat (programme, semester, grades table, goal chips) then conversational clarification, then 8-12 item adaptive diagnostic; first verified plan in under 5 minutes; one-click demo personas | Fully conversational: slow and error-prone for 20+ grades, token cost. Pure form: violates "chatbot is the interface", cannot clarify vague goals |
| Diagnostic progress | "At most N more" countdown against a hard cap + early stop framed as good news; pre-test explainer; "I don't know yet" button; optional 3-level confidence tap | Percent progress bar: the end point is unknown in a variable-length test, and slow-to-fast bars increase drop-off |
| Plan view | Three views on one model: Roadmap (semesters), This Week (board), Map (prereq/skill graph); rolling-wave depth (modules only for current semester); diff card + version history + what-if sandbox | Gantt chart: poor on mobile, implies false precision for future semesters |
| Mastery view | Dual-track skill meters (Completed outline vs Demonstrated fill), categorical levels, evidence count and recency, "Challenge this" | Radar chart as primary: kept only as a small goal-readiness overview (max 6-8 axes) |
| Explanations | One-line "because" always visible + expandable 4-slot Why panel (goal link, evidence, constraint check, why-not alternatives) built from the deterministic trace; "Verified against N rules" badge | LLM free-text rationale: can be fluent and wrong; explanations raise acceptance even when the advice is wrong (Bansal et al. 2021) |
| Overrides and nudges | "Not this" with reason chips, consequence preview before commit, weekly review ritual, max one in-app nudge per session | Push/email nudges: impossible (no outbound network) and annoying |

## 2. Chat + structured views: what the guidance says

### Nielsen Norman Group (all opened)
- Nielsen, "AI: First New UI Paradigm in 60 Years" (2023-06-18): third paradigm is "intent-based outcome specification"; "half the population in rich countries is not articulate enough to get good results"; "Future AI systems will likely have a hybrid user interface." https://www.nngroup.com/articles/ai-paradigm/
- Liu, "Prompt Controls in GenAI Chatbots: 4 Main Uses and Best Practices" (2024-08-02): controls increase feature discoverability, educate/inspire, set constraints, facilitate follow-ups; they "have lower interaction costs" than text-only. Best practices: standard icons with labels, clear names, group by function, follow conventions. https://www.nngroup.com/articles/prompt-controls-genai/
- Moran and Gibbons, "Generative UI and Outcome-Oriented Design" (2024-03-22): generative UI = "a user interface that is dynamically generated in real time by artificial intelligence"; caution: "Constantly changing UIs will cause usability problems." https://www.nngroup.com/articles/generative-ui/
- Gibbons, Mugunthan, Nielsen, "Accordion Editing and Apple Picking" (2023-09-24): users keep asking to shrink/expand and to reference earlier output; "There's no easy way to do this"; "people get lost when scrolling"; recommends compartmentalised edits and point-to-select. https://www.nngroup.com/articles/accordion-editing-apple-picking/
- Neusesser and Moran, "Designing Use-Case Prompt Suggestions" (2025-06-27): "suggestions should be positioned near the text input field"; specific beats vague; follow-up suggestions "focus on continuing a conversation". https://www.nngroup.com/articles/designing-use-case-prompt-suggestions/

Implications: chips near the composer on every turn; stable card components; long-lived objects (plan, goal, mastery) live in a panel, not in scrollback; every panel object can be referenced in chat by tap (reference chip), never by retyping.

### Microsoft Guidelines for Human-AI Interaction (opened: MSR page + HAX library)
Amershi et al., CHI 2019 (Honorable Mention). 18 guidelines, validated with 49 design practitioners against 20 AI-infused products.
G1 Make clear what the system can do; G2 Make clear how well the system can do what it can do; G3 Time services based on context; G4 Show contextually relevant information; G5 Match relevant social norms; G6 Mitigate social biases; G7 Support efficient invocation; G8 Support efficient dismissal; G9 Support efficient correction; G10 Scope services when in doubt; G11 Make clear why the system did what it did; G12 Remember recent interactions; G13 Learn from user behavior; G14 Update and adapt cautiously; G15 Encourage granular feedback; G16 Convey the consequences of user actions; G17 Provide global controls; G18 Notify users about changes.

Feature mapping (use this table in the report to show principled design):

| Guideline | Product feature |
|---|---|
| G1, G2 | First-run card: "I plan from your institute catalogue only; I do not host content"; evidence-strength labels on every estimate |
| G3, G8 | One dismissible in-app nudge per session, shown at session start |
| G9 | "Not this" override on every plan item; inline edit of goal/constraints |
| G10 | Clarifying chips when the goal is vague instead of guessing |
| G11 | Why panel + "Verified against N rules" |
| G12 | Goal bar pinned; "Since you were away" recap; resume chip after side questions |
| G14 | Replan at checkpoints (weekly review / threshold crossed), propose-then-confirm for large changes |
| G15 | Reason chips on overrides; per-item quiz feedback |
| G16 | What-if compare and consequence preview before applying an override |
| G17 | Constraints and preferences page (credit cap, weekly hours, avoid-together) |
| G18 | Plan diff card + "Catalogue changed" notice after admin edits |

### Google PAIR People + AI Guidebook (opened; licence CC BY-NC-SA 4.0, so quote and link, do not bundle)
- Explainability + Trust: "the perfect time to show explanations is in response to a user's action"; "The best explanation is likely a partial one"; categorical confidence should "Clearly indicate what action a user should take under each category of confidence"; "Numeric confidence indicators are risky"; n-best: "Showing multiple options prompts the user to rely on their own judgement"; "A misleadingly high confidence ... may cause users to blindly accept a result." https://pair.withgoogle.com/chapter/explainability-trust/
- Feedback + Control: "Acknowledge user feedback and adjust immediately - or let users know when adjustments will happen"; "Always provide a way to see, and ideally edit, data collected"; "Allow users to adjust their prior feedback and reset the system." https://pair.withgoogle.com/chapter/feedback-controls/
- Mental Models: "Be up-front about what your product can and can't do the first time the user interacts with it"; "People learn better when short, explicit information appears right when they need it." https://pair.withgoogle.com/chapter/mental-models/

## 3. Chat-to-panel interaction model

Layout
- Desktop (>= 1024 px): chat column (about 420-480 px) + canvas with tabs Plan | Mastery | Evidence. Goal bar pinned above chat: goal title, deadline, weekly hours, credit cap, plan version, feasibility state (On track / Tight / At risk / Infeasible).
- Mobile (< 768 px): chat is the home screen; cards render inline full-width; bottom nav with 4 tabs (Chat, Plan, Skills, Me); tapping "Open" on a card opens the view as a full-screen sheet with a back-to-chat button. Chips scroll horizontally.

Rules
1. One source of truth: server state (profile, evidence, goal, constraints, plan versions). Chat and canvas both render from it. A change made in chat, by direct manipulation, or by an admin edit produces the same event and the same new plan version.
2. The LLM never emits UI or facts. It picks an intent/tool; the deterministic engine returns data; the server attaches typed blocks; a fixed registry renders them. The LLM only writes the connective prose, with facts injected.
3. Chat -> panel: each card has "Open in Plan/Skills". Panel -> chat: each panel object has "Ask about this", which inserts a reference chip (for example [CH3xx] or [Plan v4]) in the composer (NN/g point-to-select).
4. Every course code, skill, rule and resource mentioned in chat is rendered as a chip resolved against the KB. A code that does not resolve is stripped and logged. This makes "recommends only KB items" visible, not just claimed.
5. Admin edit -> server re-processes -> SSE `state_changed` -> canvas refreshes and chat shows a system notice card "Catalogue changed: 1 course added. Plan re-checked: 1 change" (G18).
6. Degraded mode: on LLM timeout or rate limit, the server returns the deterministic template text for the same blocks and the UI shows a small "Buddy is running in offline mode" banner. Plans, meters and explanations still work.

Block types (fixed registry, about 12 components)
`goal_card` (propose/confirm), `clarify_chips`, `profile_form` (programme, semester, CGPA), `grades_table` (manual semester entry), `course_card`, `plan_summary`, `plan_diff`, `constraint_violation` (+ best valid option), `whatif_compare`, `quiz_item`, `mastery_meters`, `why_panel`, `gap_card` (interest vs evidence), `notice`.

Stream protocol sketch (FastAPI SSE; works with assistant-ui ExternalStoreRuntime `onNew`)
```
event: token        data: {"text": "..."}
event: block        data: {"id":"b1","type":"plan_diff","payload":{...},"panel":"plan"}
event: suggestions  data: {"chips":[{"label":"Why this?","send":"why b1"}, ...]}
event: state_changed data: {"entities":["plan","mastery"],"plan_version":5}
event: done         data: {"trace_id":"...","mode":"llm|template"}
```
Message record: `{id, role, text, blocks[], refs[], plan_version, trace_id, created_at}`. Persist it; on reload render blocks from stored payloads (no re-generation, so re-runs look identical).

Forms inside chat: implement as a "human tool" - the block renders a form, the submit posts structured JSON to a normal REST endpoint, and the chat shows a compact receipt ("Saved 6 courses for Semester 3"). In assistant-ui terms this is a tool entry with `type: "human"` whose render calls `addResult(...)` exactly once (docs: /docs/tools/tool-ui.md), handled by `onAddToolResult` in ExternalStoreRuntime.

## 4. Library and licence check (LICENSE files opened)

| Library | Licence (operative words seen) | Use |
|---|---|---|
| assistant-ui | "MIT License", "Copyright (c) 2026 AgentbaseAI Inc.", "Permission is hereby granted, free of charge, to any person obtaining a copy of this software" | Chat primitives, streaming, suggestions, tool/human-tool rendering. Runtimes: LocalRuntime, ExternalStoreRuntime (`useExternalStoreRuntime`, `onNew` required), DataStream, AssistantTransport. No hosted service required (Assistant Cloud is optional) |
| shadcn/ui | "MIT License", "Copyright (c) 2023 shadcn" | Copy-in components (Radix + Tailwind); nothing fetched at runtime |
| Vercel AI SDK | "Apache License, Version 2.0", "Copyright 2023 Vercel, Inc." | Optional. UI message stream is SSE; custom backends "implemented in a different language such as Python" are supported; set header `x-vercel-ai-ui-message-stream: v1` |
| CopilotKit | "The MIT License", "Copyright (c) Atai Barkai" | Not chosen |
| chatscope chat-ui-kit-react | "The MIT License (MIT)", "Copyright (c) 2020-2022 chatscope.io" | Not chosen |
| @xyflow/react (React Flow) | "MIT License", "Copyright (c) 2019-2025 webkid GmbH" | Prerequisite / skill map. Project asks: "Only remove this attribution, if you are subscribed to React Flow Pro." Keep the attribution |
| Recharts | "The MIT License (MIT)", "Copyright (c) 2015-present recharts" | Only if a trend line is needed |
| lucide | "ISC License" (+ MIT for Feather-derived icons) | Icons, bundled |
| Chainlit | "Apache License", "Version 2.0, January 2004", "Copyright 2023- The Chainlit team" | Not chosen (runner-up for an all-Python team) |

URLs: raw.githubusercontent.com/{assistant-ui/assistant-ui/main/LICENSE, shadcn-ui/ui/main/LICENSE.md, vercel/ai/main/LICENSE, CopilotKit/CopilotKit/main/LICENSE, chatscope/chat-ui-kit-react/master/LICENSE, xyflow/xyflow/main/LICENSE, recharts/recharts/main/LICENSE, lucide-icons/lucide/main/LICENSE, Chainlit/chainlit/main/LICENSE}; https://www.assistant-ui.com/docs/runtimes/pick-a-runtime ; https://www.assistant-ui.com/docs/runtimes/custom/external-store.md ; https://www.assistant-ui.com/docs/tools/tool-ui.md ; https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol ; https://reactflow.dev/learn/troubleshooting/remove-attribution

No-CDN checklist: build with Vite to static files and serve from the app container; system font stack or bundled woff2 (no Google Fonts link); icons from the npm bundle; no analytics; add `Content-Security-Policy: default-src 'self'; connect-src 'self'` so any accidental third-party fetch fails loudly in testing; external resource links are plain `<a target="_blank" rel="noopener">` with an "external" icon, never fetched or previewed by the service.

Risk control: time-box assistant-ui integration to one day. If it fights the custom block protocol, fall back to a hand-rolled chat list + composer in shadcn/ui (about 300 lines: message list with `role="log"`, SSE reader, chips row). The block registry and the server protocol do not change.

## 5. Goal as a first-class object - yes

```
goal: { id, type: placement_swe | core_career | higher_studies | civil_services | startup | custom,
        title, target_term (for example "placement season, Sem 7"), required_skills:[{skill_id, target_level}],
        priority, status: active | paused | achieved | abandoned,
        source: {kind: chat | form | admin, message_id}, stated_at, version }
constraints: { weekly_hours, credit_cap_per_sem, avoid_together:[[code,code]], excluded:[code], preferences:[...] }
```
- Chat edits it by proposal: the LLM extracts a patch -> `goal_card` shows before/after -> student taps Confirm / Edit -> deterministic write -> replan -> `plan_diff`.
- Vague goal ("I want a good job") -> `clarify_chips` (Software / Core / Not sure yet + "what matters most": pay, domain, location) before any plan (G10).
- Why: the brief requires never losing goal/constraints across long sessions, plan verification against constraints, goal-change adaptation, interest-versus-evidence checks and admin edits. All need structured state. Chat history stays as the audit trail (message_id on each version).
- The goal carries a deadline, which is what bounds adaptation: the Goal bar shows feasibility (On track / Tight / At risk / Infeasible) computed from remaining required work vs remaining weeks x weekly hours. When slack runs out the buddy stops silently reshuffling and shows a trade-off card (extend deadline, add hours, drop lowest-priority item, or re-scope goal).

## 6. Onboarding for cold start

Evidence
- Kim, Lee, Gweon, CHI 2019: 2x2 (web vs chatbot, formal vs casual); chatbot respondents gave more differentiated answers and satisficed less.
- Xiao et al., TOCHI (arXiv 1905.10700): about 600 participants, half Qualtrics, half AI chatbot; over 5,200 free-text responses; chatbot gave significantly higher engagement and better informativeness, relevance, specificity, clarity.
- PAIR Mental Models: keep onboarding short, introduce features when relevant.
Reading: conversation wins for open-ended items (goals, motivations, constraints in the student's words); forms win for structured items (grades, course lists). Hence hybrid.

Flow (target under 5 minutes to first verified plan)
1. Welcome card: what the buddy does and does not do (G1), then two buttons: "Start" / "Load a demo persona".
2. `profile_form` in chat: programme, current semester, CGPA (3 fields).
3. `grades_table`: pick completed courses from the catalogue per semester, grade dropdown; "paste rows" option. Each row stored with source = transcript-entered.
4. Goal: free text -> clarify chips -> `goal_card` confirm.
5. Constraints: weekly hours slider, credit cap (defaults pre-filled from rules).
6. Self-declared skills as chips, each marked "Unverified" with a "Check now (3 questions)" action.
7. Diagnostic (8-12 items) on the skills the goal needs most.
8. First plan + "Verified against N rules" + 3 suggested next chips.
Progressive profiling: weekly timetable, avoid-together pairs, minors of interest are asked only when a decision needs them.
Provenance badge on every profile item: Transcript / Assessed / Self-declared / Inferred, with strength High / Medium / Low.

## 7. Diagnostic assessment UX

Evidence
- Villar, Callegaro, Yang 2013 (Social Science Computer Review 31(6) 744-762): meta-analysis of 32 randomised experiments; constant progress indicators did not significantly reduce drop-off; fast-to-slow reduced it; slow-to-fast increased it.
- Conrad, Couper, Tourangeau, Peytchev 2010 (Interacting with Computers 22(5) 417-427): early slow progress -> more abandonment and worse ratings; intermittent feedback softened the effect.
- Ortner and Caspers 2011 (EJPA 27(3) 157-163): N=110; significant interaction of test anxiety x test mode (adaptive vs fixed); students given information about the adaptive mode performed significantly better.
- Al-Shanfari, Demmans Epp, Baber, Nazir 2020 (UMUAI): showing alignment between self-rated confidence and system-assessed performance (one combined skill meter or two separate ones) improved knowledge monitoring and performance, "particularly for low-achieving students".
- Matayoshi, Cosyn, Uzun 2021 (IJAIED 31(2)): on 1.4M+ ALEKS assessments, an early-stopping rule cut average assessment length by over 26% while keeping accuracy - supports the "stop early" framing.

Design
- Before: explainer card - "This adapts to you. Questions get harder when you are right, so missing some is expected. It is not graded and does not touch your transcript. Usually 8-12 questions, never more than 12."
- During: dots for the hard cap; text "At most 5 more"; when the stop rule fires early: "Done early - we have enough evidence." Never show a percent bar.
- "I don't know yet" button on every item: scored as incorrect with no guessing credit (deterministic), which keeps lucky guesses out of the estimate and shortens the test. (Design judgement; literature not verified this session.)
- Optional one-tap confidence after answering: Sure / Think so / Guessing. Deterministic uses: "Sure + wrong" -> misconception flag (prioritised in the plan); "Guessing + right" -> evidence weight reduced; calibration shown on the Skills page.
- Diagnostics are untimed. Timed mode only for mock tests, with an admin-set extended-time multiplier (WCAG 2.2.1 Timing Adjustable).
- After: per-item formative feedback (Shute 2008: nonevaluative, supportive, timely, specific) - what was tested, the correct reasoning, the KB module to revisit - then skill meters.
- Runner in focused full-screen mode (chat hidden) to prevent asking the buddy for answers; resume after refresh.

## 8. Plan visualisation

Depth (answers "how deep should the roadmap go"): rolling wave.
- Future semesters: course level only (code, credits, type, why).
- Current semester: course -> module -> resource / exercise / quiz checkpoint, with hour estimates.
- Lectures are never plan nodes; they are links inside a module's resource list.

Views
1. Roadmap: one column per semester (accordion on mobile), course cards, credit total vs cap per column, milestone lane (internship window, placement season, exam dates), goal deadline marker. Degree-audit strip on top: credits earned / required per category (core, elective, open, minor).
2. This Week: checklist board for the current week, hours planned vs available, "carried over" tags, quiz checkpoint. Default home on mobile.
3. Map: prerequisite / skill graph (React Flow + dagre), nodes coloured by mastery state with icon + label, tap -> Why panel. Provide a list alternative for small screens and screen readers.
4. History: plan versions with trigger (quiz result, goal change, override, admin edit), compare any two, restore.
5. What-if sandbox: "what if I cap at 18 credits / drop the minor / switch to a core goal" -> solver runs on a copy -> `whatif_compare` (graduation term, credits per semester, hours per week, readiness date, rule violations) -> Apply or Discard.

Plan diff card (the main adaptation artefact): header "Plan v4 -> v5, triggered by mid-sem quiz (42%)"; rows Added / Removed / Moved / Kept, each with a one-line reason and rule/evidence chips; footer "Trade-off: +3 h/week for 4 weeks; elective X deferred to Sem 6"; buttons Accept / Adjust / Why.

Impossible request card: lists violated rules with rule id and source, then "Closest valid option" with one-tap apply (for example: requested 30 credits; cap is N; best valid plan takes N credits and defers two electives).

## 9. Mastery visualisation (open learner model)

Evidence opened
- Bull and Kay 2016, SMILI (IJAIED): framework for designing OLM and learning-analytics interfaces.
- Bull 2020 (IEEE TLT 13(2) 425-448): inspectable models prompt reflection and planning; learner-system discussion or editing "may" improve model accuracy.
- Bull, Ginon, Boscolo, Johnson 2016 (LAK '16 pp. 30-39): persuadable OLM - learners can propose changes to the model; studied university students' reactions, uptake likelihood, perceptions of a range of visualisations and preferences for viewing evidence.
- Al-Shanfari et al. 2020: two quantities (confidence, performance) in one or two skill meters both worked.
- Abdi, Khosravi, Sadiq, Gasevic 2020 (LAK '20 pp. 360-365): RCT; adding an OLM to an educational recommender raised engagement and perceived effectiveness but made navigation harder and in some cases decreased engagement, understandability and sense of fairness.
- Guerra, Hosseini, Somyurek, Brusilovsky 2016 (IUI '16): Mastery Grids (OLM + social comparison); effects depend on learner characteristics such as gender and achievement-goal orientation.

Design
- Primary: dual-track skill meter per skill. Outline = Completed (course passed / modules done). Fill = Demonstrated (tested evidence). Label, not just colour: Not assessed / Emerging / Developing / Proficient / Mastered.
- Evidence strength next to the bar: number of graded items and recency ("5 items, last tested 9 days ago"). Low evidence shows a hatched bar and a "Take a 3-question check" action. No numeric probabilities (PAIR).
- Tap a meter -> evidence ledger: each event with date, source, weight, effect on the estimate.
- "Challenge this": the student disputes an estimate ("I already know this") -> the system does not just accept; it offers a short check -> outcome updates the model and is logged. Same path for "never assign already-mastered content".
- Goal readiness panel: required skills for the goal as a checklist with three evidence columns (Coursework, Tested, Applied in project/mock) and one overall state. A small radar (max 8 axes) is optional decoration here only.
- No leaderboard or peer comparison.
- Completed vs demonstrated is stated in words on the course card: "Passed (grade C) - proficiency not yet demonstrated: 2 of 5 skills tested below target."

## 10. Explanation UX

Evidence opened
- Herlocker, Konstan, Riedl 2000 (CSCW pp. 241-250): experimental evidence "that providing explanations can improve the acceptance of ACF systems."
- Conati, Barral, Putnam, Rieger (arXiv 1912.04464): explanations of ITS hints increased trust, perceived usefulness and intention to reuse; access to explanations and learning gains were modulated by user characteristics.
- Kizilcec 2016 (CHI): three transparency levels in peer assessment; when expectations were violated trust dropped and an explanation of the procedure restored it; too much information eroded trust again; when expectations were met transparency made no difference.
- Kulesza et al. 2013 (VL/HCC pp. 3-10): completeness mattered more than soundness for mental models; oversimplified explanations cost trust.
- Bansal et al. 2021 (CHI, arXiv 2006.14779): "explanations increased the chance that humans will accept the AI's recommendation, regardless of its correctness."
- Bucinca, Malaya, Gajos 2021 (Proc. ACM HCI / CSCW, arXiv 2102.09692): N=199; cognitive forcing designs "significantly reduced overreliance" but received the least favourable ratings.
- Miller (arXiv 1706.07269): explanation research should draw on how people explain to each other. (The contrastive point is in the body, not the abstract opened.)

Design
- Layer 1 (always visible, one line): "Because: needed for your SWE goal and your tested level is Developing."
- Layer 2 (Why panel, four fixed slots, filled from the planner's trace, same text every run):
  1. Goal link - which goal skill this serves.
  2. Evidence - the mastery state and the events behind it.
  3. Constraint check - prerequisites met, offered this semester, credits within cap (rule ids).
  4. Why not something else - top 2 rejected alternatives with the rule or score that rejected each.
- Layer 3: "Verified against N rules" badge that expands to the checklist (each rule: pass/fail, source). This is the answer to over-trust: explanations are checkable, not persuasive.
- Trigger explanations when expectations are violated (plan changed, request refused, estimate dropped) - push the diff card with reasons; otherwise keep them on demand.
- Use forcing sparingly: only for irreversible or high-stakes steps (dropping a minor, changing the goal) present 2-3 options with trade-offs instead of a single Accept.
- Interest-versus-evidence `gap_card`: neutral wording, stated interest next to the evidence, three options (keep goal with catch-up cost, extend timeline, explore an adjacent goal) and "decide later".

## 11. Feedback, overrides, nudges

- Quiz feedback: immediate, specific, nonevaluative, with the next action (Shute 2008). No peer comparison.
- Override: "Not this" on any plan item -> reason chips (Already know it -> check; Not interested; Too heavy this semester; Timetable clash; Other) -> consequence preview -> commit -> stored as a decision with reason and shown in History. Overrides are constraints for the solver, not notes for the LLM.
- Acknowledge every override in the same turn with what changed (PAIR).
- Weekly review: one card per week - done, missed, carried over, proposed changes - Accept all / Adjust. Replanning is batched here or at a threshold crossing, not on every answer (G14).
- Nudges: in-app only; a "Since you were away" card at session start (what changed, what is due, one suggested action); one per session; dismiss and snooze.

## 12. Accessibility and responsive baseline (WCAG 2.2, W3C Recommendation 12 December 2024)

- 1.4.3 (AA): text contrast "at least 4.5:1". 1.4.11 (AA): non-text contrast "at least 3:1".
- 1.4.1 (A): "Color is not used as the only visual means of conveying information" -> mastery states carry icon + label.
- 1.4.10 (AA) Reflow: no two-dimensional scrolling -> roadmap collapses to per-semester accordion; graph has a list alternative.
- 2.5.8 (AA): targets "at least 24 by 24 CSS pixels" -> chips and buttons 44 px high on touch.
- 2.1.1 (A): all functionality keyboard operable (quiz options, chips, diff actions).
- 2.2.1 (A): time limits adjustable -> extended-time setting for timed mocks.
- 4.1.3 (AA): status messages programmatically determinable -> chat list `role="log"` with polite live region (announce completed messages, not each token), `role="status"` for "plan updated", `role="alert"` only for errors.
- Also: `prefers-reduced-motion`, visible focus, resumable tests, skeleton states, system fonts, JS budget about 300 kB gzipped so it loads quickly on a mid-range phone.

## 13. Screen list

| # | Screen | Primary job | Priority |
|---|---|---|---|
| 1 | Chat home (Goal bar + chat + canvas) | Ask, decide, see what changed | Must |
| 2 | Onboarding (inside chat) | Profile + goal + diagnostic -> first verified plan in under 5 min | Must |
| 3 | Plan: Roadmap / This Week / Map | See and verify the plan at semester, week and dependency level | Must |
| 4 | Skills (mastery) | What I know, how sure the system is, completed vs demonstrated, goal readiness | Must |
| 5 | Assessment runner | Diagnostic, quiz, timed mock in focus mode | Must |
| 6 | Academic record and preferences | Manual entry of semester courses, credits, grades; constraints; provenance | Must |
| 7 | History (evidence ledger + plan versions + decisions) | Make long-term memory visible; compare and restore | Should |
| 8 | Catalogue browser | Every course/resource/rule with full metadata and source link; "Ask about this" | Should |
| 9 | Admin | Edit profiles, scores, catalogue; inject signals; reprocess log; reset; link to DB viewer | Must |
| 10 | Persona lab | Run 50-100 simulated personas; fork a persona (strong vs weak quiz) and view plan diffs side by side | Should (demo differentiator) |

Team split: 2 people on frontend. Week 1: chat shell, block registry, onboarding forms, academic record. Week 2: plan views, skills page, assessment runner, why panel. Week 3: diff/history/what-if, admin, persona lab, accessibility pass. Week 4: polish and video.

## 14. Ten signature moments for a 3-5 minute video

1. One click "Load persona" then 90-second onboarding in chat (form cards + chips) ending in a plan stamped "Verified against 14 rules".
2. Vague goal "I want a good job" -> clarifying chips -> Goal card confirmed and pinned in the Goal bar.
3. Adaptive diagnostic: "At most 5 more", "I don't know yet", confidence taps, early stop; self-declared "Python: advanced" stays Unverified until a 3-question check.
4. Tap a course card -> Why panel with goal link, evidence, rule checks, and "Why not the other elective?" answered contrastively.
5. Fork the future: same persona, strong vs weak mid-sem quiz, split-screen plan diff v5a / v5b with reasons and trade-offs.
6. Impossible request (too many credits + minor below the CGPA cut-off) -> constraint card naming the rules -> "Closest valid option" applied in one tap.
7. Reality check: interest vs evidence gap card -> student picks an option -> goal version changes -> plan re-diffed -> decision logged in History.
8. Judge move: admin adds a new elective and edits a score -> chat shows "Catalogue changed" notice -> plan picks it up with explanation -> Reset returns to seed.
9. Side question (an academic rule) answered with a rule citation -> "Back to your plan" resume chip; next-day session opens with "Since you were away" recap.
10. Completed is not demonstrated: passed course shows an outlined bar; timed mock fills it; goal readiness flips to Demonstrated. End by cutting the LLM: offline-mode banner, plan and explanations still work.

## 15. Ideas likely to be unique

- "Verified against N rules" proof badge with expandable checklist on every plan.
- Reference chips that only render for KB entities (visible grounding guarantee).
- Persuadable learner model: "Challenge this" -> short check instead of accepting or ignoring the claim.
- Fork-the-future split view for adaptation evidence, driven from the Persona lab.
- Feasibility state on the Goal bar that bounds adaptation by the goal deadline.
- Evidence ledger: every estimate traceable to dated events with source and weight.
- Offline (template) mode demonstrated on camera.

## 16. All source URLs

NN/g: https://www.nngroup.com/articles/ai-paradigm/ ; https://www.nngroup.com/articles/prompt-controls-genai/ ; https://www.nngroup.com/articles/generative-ui/ ; https://www.nngroup.com/articles/accordion-editing-apple-picking/ ; https://www.nngroup.com/articles/designing-use-case-prompt-suggestions/
Microsoft: https://www.microsoft.com/en-us/research/publication/guidelines-for-human-ai-interaction/ ; https://www.microsoft.com/en-us/haxtoolkit/library/
PAIR: https://pair.withgoogle.com/chapter/explainability-trust/ ; https://pair.withgoogle.com/chapter/feedback-controls/ ; https://pair.withgoogle.com/chapter/mental-models/
W3C: https://www.w3.org/TR/WCAG22/ ; https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html ; https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html
Papers (DOI): 10.1145/3290605.3300233 (Amershi) ; arXiv 2006.14779 (Bansal) ; arXiv 2102.09692 / 10.1145/3449287 (Bucinca) ; arXiv 1912.04464 (Conati) ; 10.1145/2858036.2858402 (Kizilcec) ; 10.1109/VLHCC.2013.6645235 (Kulesza) ; 10.1145/358916.358995 (Herlocker) ; arXiv 1706.07269 (Miller) ; 10.1007/s40593-015-0090-8 (Bull and Kay) ; 10.1145/2883851.2883853 (Bull et al. 2016) ; 10.1109/TLT.2020.2978473 (Bull 2020) ; 10.1007/s11257-019-09253-4 (Al-Shanfari) ; 10.1145/3375462.3375520 (Abdi) ; 10.1145/2856767.2856784 (Guerra) ; 10.1177/0894439313497468 (Villar) ; 10.1016/j.intcom.2010.03.001 (Conrad) ; 10.1027/1015-5759/a000062 (Ortner) ; 10.1145/3290605.3300316 (Kim) ; arXiv 1905.10700 (Xiao) ; 10.3102/0034654307313795 (Shute) ; 10.1007/s40593-021-00240-8 (Matayoshi)
Metadata only, results unverified: 10.1007/s11257-016-9186-6 (Long and Aleven) ; 10.1016/j.compedu.2020.103878 (Hooshyar) ; 10.1016/j.knosys.2007.11.015 (Kerly) ; 10.1007/s11257-011-9117-5 (Tintarev)
