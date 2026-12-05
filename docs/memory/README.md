# How the buddy's memory works

**Built.** My Buddy keeps a long-term memory for each student: short notes about them (facts, preferences,
decisions, people, ongoing work) and a three-part profile it reads at the start of every chat. This page is the
architecture of that memory: where it lives, what reads it, what writes it, and what the student can do about it.

The code is `apps/api/src/api/memory/` (the store, search, tools and the writer), with its callers in
`api/chat.py`, `api/buddy_tools.py`, `api/proactive.py` and `api/routes/learner_model.py`. The tables are the
Postgres `memory` schema, from migration `0011_create_memory.py`.

## The rules it is built on

1. **The chat can read memory but can't quietly write it.** The model answering a message gets read-only tools
   (`memory/tools.py` has no write tool). Memory changes in three ways only:
   - a separate model call after a conversation ends (consolidation);
   - `remember_this` and `forget_this`, which the chat may call only when the student asks in words;
   - the student's own edits.
2. **One student, one store.** Every row belongs to one `user_id`, directly or through its note. A store object
   is built for one student on the caller's connection (`create_store(conn, user_id)`), and every query filters
   by that id. Deleting the user deletes their memory (`ON DELETE CASCADE`).
3. **Every change is a commit.** Each batch of changes is one `memory.events` row. Note and profile revisions
   point to it, so any change can be shown as a diff, and the history says who made it (consolidation, chat,
   student).
4. **Memory is data, not instructions.** The chat's system prompt says text inside `<profile>`, `<memory_index>`
   and `<retrieved_memory>` is data. A note can't change the buddy's rules.
5. **The student decides.** With the `memory` consent off nothing new is written, not even the transcript. They
   can see every fact, correct or delete it, and clear everything.
6. **Memory is best effort.** If the model or the database fails while consolidating, the chat still works and
   the conversation stays in `chat_messages`. Nothing the roadmap plans with depends on memory.

## In one picture

```mermaid
flowchart LR
  subgraph W["Writes"]
    CON["Consolidation<br/>memory/consolidate.py<br/>after a chat ends"]
    RT["remember_this · forget_this<br/>buddy_tools.py<br/>only when asked"]
    ST["Student edits<br/>What Kibo knows<br/>memory/review.py"]
    CLR["Clear buddy memory<br/>DELETE /api/me/chat"]
  end
  subgraph DB["Postgres · schema memory · every row is one student's"]
    T[("transcripts")]
    N[("notes · note_facts<br/>note_aliases · note_links")]
    P[("profiles")]
    H[("events · note_revisions<br/>profile_revisions")]
    N -- "each change" --> H
    P -- "each change" --> H
  end
  subgraph R["Reads"]
    CH["Chat turn<br/>profile + index + top hits<br/>memory_search · read · list"]
    BELL["Bell writer<br/>proactive.py"]
    KN["What Kibo knows<br/>and the data export"]
  end
  CON --> T
  CON --> N
  RT --> N
  ST --> N
  CON --> P
  ST --> P
  CLR -. "deletes all" .-> DB
  DB -- "read only" --> R
```

The student's own assistant over MCP (`docs/mcp/`) never sees memory: `api/mcp_server.py` serves the roadmap,
mastery, courses and calendar only.

## The tables

```mermaid
erDiagram
  USERS ||--o{ NOTES : "owns"
  USERS ||--o| PROFILES : "has one"
  USERS ||--o{ EVENTS : "commits"
  USERS ||--o{ TRANSCRIPTS : "chats"
  NOTES ||--o{ NOTE_FACTS : "holds"
  NOTES ||--o{ NOTE_ALIASES : "is found by"
  NOTES ||--o{ NOTE_LINKS : "links to"
  NOTES ||--o{ NOTE_REVISIONS : "versions"
  EVENTS ||--o{ NOTE_REVISIONS : "groups"
  EVENTS ||--o| PROFILE_REVISIONS : "groups"

  NOTES {
    bigint note_pk PK "the column is pk"
    bigint user_id FK
    text note_id "slug"
    text type "fact, preference, person…"
    text body "markdown cache"
    date archived_at
    timestamptz deleted_at "soft delete"
  }
  NOTE_FACTS {
    bigint id PK
    bigint note_pk FK
    text content "one statement"
    date stated_on
    text source_session "chat-N or student"
    timestamptz deleted_at
  }
  NOTE_ALIASES {
    bigint note_pk FK
    text alias "lowercase keyword"
  }
  NOTE_LINKS {
    bigint from_note_pk FK
    text to_note_id "[[id]] in a fact"
  }
  EVENTS {
    bigint id PK
    bigint user_id FK
    text kind "consolidate, chat, student…"
    text message
  }
  NOTE_REVISIONS {
    bigint note_pk FK
    int version
    text op "create, update, delete…"
    text snapshot "markdown, for diffs"
    text state "JSON, for restore"
    text actor
    bigint event_id FK
  }
  PROFILES {
    bigint user_id PK
    text life_context
    text communication_style
    text autonomy
  }
  PROFILE_REVISIONS {
    bigint event_id PK
    text before_state
    text after_state
  }
  TRANSCRIPTS {
    bigint user_id PK
    text id PK "chat-N or buddy-note-N"
    text transcript
    text consolidated_hash
    int consolidated_chars "read so far"
  }
```

- **A note** is one subject: a person, an organisation, a fact, a preference, a decision, a workstream (an ongoing
  piece of work, such as a topic they're stuck on) or a day log. Its content is its **facts**, one durable
  statement each, ideally dated: *"Has lab every Wednesday 2-5 pm; stated on 2026-11-26."*
- **Aliases** are the keywords a note is found by. Consolidation must give a new note at least three, including
  likely synonyms, because search is literal.
- **Links** are `[[note-id]]` references inside facts, kept as rows so a note's neighbours can be found.
- `notes.body` is the note rendered as Markdown with YAML frontmatter. It is a cache, written in the same
  transaction as the rows. The facts and aliases tables are the truth.
- **The profile** has three sections the buddy reads first: life context (who they are, what they study, key
  people, ongoing work), communication style, and autonomy (when to act without asking). Each starts as a default
  line until something supports a change.
- **Transcripts** are the conversations handed to consolidation. `consolidated_chars` and `consolidated_hash`
  record how much of each was already read, so a reopened conversation adds only its new messages.

The demo students start with seeded memory from `data/seed/memory/*.csv` (45 notes, 56 facts, 20 profiles),
loaded by `api/seed.py` like any other schema.

## Reading memory in a chat turn

Memory reaches the chat in three ways: always in the system prompt, as the best keyword hits for the message, and
through tools the model may call.

```mermaid
sequenceDiagram
  autonumber
  participant S as Student
  participant C as chat.py
  participant M as memory store
  participant L as Model (LiteLLM)
  S->>C: message
  C->>M: profile_text() and index_text()
  M-->>C: <profile> (≤2,500 chars), <memory_index> (≤3,000)
  C->>M: search(message, limit 3)
  M-->>C: top hits → <retrieved_memory> (≤1,200 chars)
  C->>L: system rules + learner state + memory block + hits + history, with tools
  loop up to 6 tool rounds
    L->>C: memory_search / memory_read / memory_list
    C->>M: read only
    M-->>C: results (a note ≤4,000 chars, a list ≤60 notes)
    C->>L: tool result
  end
  L-->>S: streamed answer
```

- **The index** groups notes by type, newest first, up to 10 per type with a one-line summary each. It tells the
  model what exists, so it knows what to look up.
- **Search** (`memory/search.py`) is keyword matching, with no embeddings. The message is split into tokens
  without stopwords, and each note scores per token:

  | The token… | Score |
  | --- | --- |
  | is an alias | 10 |
  | is in the note's id | 8 |
  | starts an alias (4+ letters) | 6 |
  | has an alias at its start (4+ letters) | 5 |
  | appears in the facts | 1 per hit, up to 5 |

  A saved transcript scores 3 less. A query in other words ("Italian noodles" for a note aliased "pasta") misses
  by design, and the tool tells the model to retry with different words. This is cheap, predictable and needs no
  outbound call other than the configured model.
- The bell writer (`proactive.py`) puts the same profile and index into the prompt that writes a buddy note, so a
  nudge can mention what the student said. It doesn't search or call tools.

## Writing memory: consolidation

When a conversation ends, a background thread hands its transcript to `consolidate()`. A conversation ends when
the student presses "New conversation" or reopens an older one; it never ends on its own. A one-tap answer to a
bell note goes the same way as a two-line conversation (`buddy-note-N`).

```mermaid
flowchart TD
  A["Conversation ends<br/>New conversation · reopen another · bell answer"] --> B{"memory consent on?"}
  B -- no --> X["Nothing saved, not even the transcript"]
  B -- yes --> C["Save the transcript<br/>memory.transcripts"]
  C --> D{"Already consolidated<br/>(same hash)?"}
  D -- yes --> Y["Stop"]
  D -- no --> E["Take only the new part<br/>unconsolidated_text"]
  E --> F["Pick up to 10 candidate notes<br/>alias or id found in the text"]
  F --> G["Model call: CONSOLIDATION_PROMPT<br/>JSON mode · temperature 0.2"]
  G --> H{"Valid JSON?"}
  H -- no --> G2["Ask once more: only the JSON<br/>temperature 0.1"]
  G2 --> H2{"Valid JSON?"}
  H2 -- no --> Z["Skip; the transcript stays<br/>unconsolidated"]
  H -- yes --> I{"Has a profile_patch?"}
  H2 -- yes --> I
  I -- "no, but has ops" --> J["Preview: apply the ops,<br/>propose the profile from the new notes,<br/>roll back"]
  J --> K
  I -- "yes, or no ops" --> K["One memory commit<br/>advisory lock · head unchanged?"]
  K --> L["apply_ops: create · update · delete<br/>at most 40"]
  L --> M["update_profile(patch)"]
  M --> N["mark_consolidated<br/>hash + characters read"]
```

**What the model returns.** One JSON object: a list of `ops` and an optional `profile_patch`. The prompt
(`memory/prompts.py`) says to keep only durable things, date every fact, prefer updating a note over creating a
duplicate, correct a wrong fact by removing it and adding a dated correction, and never invent. A session with
nothing durable returns `{"ops": []}`. `memory/jsonx.py` pulls the object out of replies that wrap it in reasoning
blocks, code fences or an extra object.

**How the ops are checked** (`apply_ops`). The model proposes; the code decides what is stored.

```mermaid
flowchart LR
  O["op from the model"] --> K{"kind"}
  K -- create --> C1{"an id we<br/>already have?"}
  C1 -- yes --> C2["Merge: add the new facts<br/>and aliases to that note"]
  C1 -- no --> C3["New note: unknown type → fact,<br/>no facts → refused,<br/>id made unique, id added as alias"]
  K -- update --> U1{"note exists?"}
  U1 -- no --> E1["Refused"]
  U1 -- yes --> U2["add_facts · remove_facts<br/>add_aliases · add_links"]
  K -- delete --> D1{"a workstream?"}
  D1 -- yes --> D2["Archived, not deleted"]
  D1 -- no --> D3["Soft-deleted"]
  K -- other --> E2["Refused"]
```

- At most 40 ops per conversation. A "session" type from the model becomes "fact": transcripts are not notes.
- An op that changes nothing saves nothing, and a commit with no revisions is removed.
- The refused ops are listed in the line `consolidate()` returns ("Skipped: …"). The chat thread doesn't keep it.

**The profile.** If the model sent a `profile_patch`, it is used. If it sent ops but no patch, the ops are applied
in a transaction that is rolled back. A second, smaller model call (`PROFILE_PROMPT`) then rewrites the three
sections from the updated notes, and the patch it returns is applied for real with the ops. Each section is kept
under about 400 to 500 characters, and a section with no evidence is returned unchanged.

**Two writers at once.** Every write takes a Postgres advisory lock for the student
(`pg_advisory_xact_lock(hashtext('memory'), user_id)`), so one change runs at a time. Consolidation also notes
the latest commit before its model call. If another change landed in the meantime, it stops with "Memory changed
while preparing this update" instead of overwriting it.

**The settings** come from the api's own env through `api/llm.py`: the model, `LLM_MAX_TOKENS_MEMORY` for
consolidation and `LLM_MAX_TOKENS_PROFILE` for the profile call. Every call goes through LiteLLM to the configured
provider, as the problem statement requires.

## Writing memory: when the student asks

`remember_this` and `forget_this` (`api/buddy_tools.py`) act at once, without a preview card. The chat's rules
let the model call them only when the student clearly asks: "remember that…", "forget that…".

```mermaid
flowchart TD
  A["'Remember that I have lab on Wednesdays'"] --> B{"memory consent on?"}
  B -- no --> B1["Tool error: the buddy says memory is off<br/>and where to turn it on"]
  B -- yes --> C{"Same fact already kept?"}
  C -- yes --> C1["'already remembered'"]
  C -- no --> D["New note: one fact, kind fact,<br/>preference or decision · actor chat"]
  F["'Forget my lab timings'"] --> G["memory_search or memory_list<br/>finds the note"]
  G --> H{"More than one could be meant?"}
  H -- yes --> H1["Ask which"]
  H -- no --> I["delete_note · actor chat<br/>a workstream is archived"]
  I --> J["The profile catches up<br/>when the conversation ends"]
```

## The student's view and control

"What Kibo knows" (`routes/learner_model.py`, `memory/review.py`) shows every live fact. Each fact has:
- its date: the "stated on" date in the text, else the first revision that held it;
- its source: **buddy** (from a conversation), **asked** (`remember_this`) or **student** (they wrote it);
- a state: CURRENT, or STALE after 180 days ("may be out of date, still used").

```mermaid
flowchart LR
  P["What Kibo knows"] --> E["Edit a fact<br/>PUT /api/me/knows/memory/facts/{id}"]
  P --> D["Delete a fact<br/>DELETE /api/me/knows/memory/facts/{id}"]
  P --> R["Edit or reset a profile section<br/>PUT /api/me/knows/memory/profile/{key}"]
  P --> C["Memory consent<br/>Privacy & data"]
  P --> X["Download my data<br/>GET /api/me/knows/export"]
  P --> K["Clear buddy memory<br/>DELETE /api/me/chat"]
  E --> E1["'text; stated on today.'<br/>actor student · source_session student"]
  D --> D1["Soft-delete the fact;<br/>the last fact removes the note"]
  R --> R1["A dated profile revision<br/>kind student"]
  C --> C1["Off: nothing new is written;<br/>what is kept stays until cleared"]
  K --> K1["Hard delete: notes, history,<br/>profile, transcripts, every chat,<br/>bell notes, onboarding notes"]
```

- **The student's correction wins.** A corrected fact is saved with the student as its source. Consolidation only
  drops facts it explicitly rewrites, so it doesn't overwrite a correction by accident.
- **Removing a note.** Deleting a fact on the page always removes it, even from a workstream. `forget_this` and
  a consolidation delete archive a workstream instead, so an ongoing topic isn't lost to one stray op.
- **Clear buddy memory** (`chat.forget`) is a real delete in one transaction, not a soft one. Previews the chat
  made stay, because they belong to the roadmap's history.
- **The export** (`GET /api/me/knows/export`) includes the memory notes and profile exactly as the page shows them.

## Note lifecycle

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Live: create
  Live --> Live: update
  Live --> Archived: delete a workstream
  Live --> Deleted: delete anything else
  Archived --> Deleted: student deletes its last fact
  Deleted --> Live: restore (store only)
```

- **Create** comes from consolidation or `remember_this`. **Update** changes facts, aliases or links, and each
  change is a new revision.
- **Delete a workstream**, from `forget_this` or a consolidation op, archives it. Any other note is
  soft-deleted, and so is any note whose last fact the student deletes on the page.
- **Restore** to an earlier commit exists in the store, but no page uses it yet.
- **Clear buddy memory**, or deleting the account, removes the rows in every state.

A soft-deleted note or fact stays in the table with `deleted_at` set, so its history and diffs still work. Search,
the index and the page skip it. An archived workstream is still found by search and listed in the index, marked
`archived: true`, and the page shows it as archived.

## Limits worth knowing

- **Search is literal.** Recall depends on good aliases. A synonym the aliases don't cover is missed until the
  model retries with other words.
- **A failed consolidation isn't retried on its own.** The transcript stays in `memory.transcripts`, not marked
  as read. It is picked up only if that conversation is reopened and ends again. The store has `pending_sessions()`
  for a retry job, but nothing calls it yet.
- **History is kept but not shown.** The store can list commits, diff one and restore memory to an earlier commit
  (`history`, `diff`, `restore` in `memory/pg_store.py`). No page or route uses them yet. The student's controls
  are the per-fact edits and the full clear.
- **The profile lags a forget.** After `forget_this`, the profile is rewritten only when the conversation ends.

## Where to look

| What | File |
| --- | --- |
| The note model, ids, frontmatter and index text | `apps/api/src/api/memory/store.py` |
| The store interface and the default profile | `apps/api/src/api/memory/base.py` |
| The Postgres store: rows, revisions, commits, locks, diff, restore | `apps/api/src/api/memory/pg_store.py` |
| Consolidation and the op checks | `apps/api/src/api/memory/consolidate.py` |
| The two prompts | `apps/api/src/api/memory/prompts.py` |
| The profile block and the profile call | `apps/api/src/api/memory/profile.py` |
| Keyword search | `apps/api/src/api/memory/search.py` |
| The read-only chat tools | `apps/api/src/api/memory/tools.py` |
| The student's view and edits | `apps/api/src/api/memory/review.py`, `apps/api/src/api/routes/learner_model.py` |
| `remember_this`, `forget_this` | `apps/api/src/api/buddy_tools.py` |
| When a conversation is consolidated, and the full clear | `apps/api/src/api/chat.py` |
| The consent scope | `apps/api/src/api/consent.py` |
| The tables | `apps/api/src/api/migrations/versions/0011_create_memory.py` |
| Seeded memory for the demo students | `data/seed/memory/*.csv` |
