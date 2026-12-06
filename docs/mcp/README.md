# Kibo as an MCP server

**Built** (phases 1 and 2; see [What was built](#what-was-built)). A student connects Kibo to an assistant they already use (Claude Desktop, Cursor, any MCP client) and asks
it about their roadmap, mastery, courses and calendar. The assistant can also *propose* a change; the proposal
appears in Kibo as a preview card, and nothing changes until the student accepts it there.

## In one picture

```mermaid
flowchart LR
  C["MCP client<br/>on the student's laptop"] -- "POST /mcp<br/>Bearer kibo_pat_…" --> M
  subgraph API["api · FastAPI · 127.0.0.1:8080"]
    M["/mcp<br/>api/mcp_server.py"] --> R["tools.READERS<br/>(same as My Buddy)"]
    M --> P["tools.propose<br/>→ store_proposal"]
    P --> B["bell notification<br/>with the preview card"]
  end
  S["Student in Kibo"] -- "accept / reject" --> B
```

The arrow only points in. The api makes no new outbound call: it serves requests the way it already does.

## Why this fits the rules

The problem statement (`docs/reference/problem-statement.pdf`) sets two rules that matter here:

- Section 5: every LLM and embedding call goes through LiteLLM, configured by `LLM_MODEL`, `LLM_API_KEY`,
  `LLM_API_BASE`.
- Section 6, Working Prototype: *"No other network calls: no outbound calls except to the configured model
  provider."*

| Rule | How the plan keeps it |
| --- | --- |
| No outbound calls | `/mcp` is a server endpoint. The tools read Postgres and Redis and call the engine, as they do for My Buddy. Kibo never calls the client back, and makes no call to anything outside the compose network. |
| No outbound calls | Tokens are issued and checked by Kibo itself (a table in our Postgres). No outside identity provider: no Auth0, no Google sign-in, no token introspection over the network. |
| No outbound calls | The `mcp` Python SDK has no telemetry. Before adding it, check its dependency tree (`uv tree --package mcp`) and pin the version. Nothing else is added. |
| No outbound calls | The api stays published on `127.0.0.1:8080` only (`docker-compose.yml`). Nothing opens a public URL: no ngrok or other tunnel, in compose or in the docs. A web assistant (claude.ai, chatgpt.com) can't reach it, and the README says so. |
| All LLM calls through LiteLLM | Kibo's own model calls are unchanged. The MCP tools call no model at all: they return what code computed. The assistant's model is the student's own client, outside the system we submit. |
| The model only writes words | Write tools only create a proposal through `store_proposal`, which builds the plan with the engine and checks it. There is no MCP tool to accept, reject or apply. |

For the demo, connect with the **MCP Inspector**, which calls tools without any model, or with
`apps/api/scripts/mcp_demo.py` (phase 3), which drives the tools with the model from the same `LLM_*` variables
through LiteLLM. Don't show an outside assistant as Kibo's brain in the video.

## Decisions

1. **Transport: streamable HTTP, stateless, mounted on the api at `/mcp`.** No new service or container. Stateless
   mode (`stateless_http=True`, JSON responses) needs no session store and works with several workers.
2. **One source for tool definitions.** The MCP tool list is generated from `tools.READ_TOOLS` and
   `tools.WRITE_TOOLS` (their `name`, `description` and `parameters` become the MCP `name`, `description` and
   `inputSchema`). Use the SDK's low-level `Server` (`list_tools` / `call_tool`), not FastMCP decorators, so the
   JSON schemas are reused as they are and a tool added for My Buddy shows up here too.
3. **One dispatcher.** The read and write branch of `chat.run_tool` (`api/chat.py`) moves into
   `tools.call(db, uid, name, args)`, which both the chat and MCP use. `fit_json` moves with it. The chat keeps
   its own extras (memory tools, cards, the proposals list) around that call.
4. **Auth: personal access tokens, made by the student.** Created on Profile → *Connected assistants*,
   shown once, stored as a SHA-256 hash (like the session ids in `api/security.py`). Students only:
   an admin account can't create one. OAuth (MCP's authorisation spec, with Kibo as the authorisation server) is
   left for later; it would still need no outside call.
5. **Two scopes per token.** `read`, or `read` + `propose`. The student picks when creating it. Read is the
   default.
6. **Previews reach the student through the bell.** The web app shows proposal cards in the chat and in bell
   notifications (`buddy_notifications.proposal_id`, `routes/notifications.py`). An MCP proposal adds a bell row
   (`family = 'mcp'`, `kind = 'suggestion'`, `trigger_key = 'mcp:<proposal id>'`) with the card attached. The
   student accepts or rejects it there, through the existing `POST /api/me/proposals/{id}`.
7. **Creating a token is the consent.** No new consent scope. The *Connected assistants* card shows each
   token's name, scope, created and last used dates, with a Revoke button. Revoking deletes the token; the assistant's next call is refused.

## The tools

### Read (scope `read`)

Every entry in `tools.READ_TOOLS`, called through `tools.READERS`:

`get_plan`, `get_mastery`, `explain_module`, `find_topic`, `list_goals`, `list_tracks`, `find_resources`,
`list_electives`, `compare_goals`, `get_guidance`, `get_record`, `get_term_courses`, `get_course`, `get_calendar`,
`get_progress`, `cgpa_what_if`.

From `buddy_tools`: `get_my_calendar` and `get_notifications`.

`find_resources` returns a `card` for the web page; MCP drops it and returns the rest, as the chat does for the
model.

### Propose (scope `propose`)

Every entry in `tools.WRITE_TOOLS` plus `make_it_fit`, called through `tools.propose` / `tools.make_it_fit`:

`change_goal`, `change_deadline`, `set_hours`, `add_break`, `remove_break`, `add_test`, `remove_test`,
`set_college_courses`, `choose_elective`, `claim_known`, `change_several`, `add_track`, `remove_track`, `add_topic`,
`remove_topic`, `focus_topic`, `move_course_module`, `replan_missed`, `set_goals`, `make_it_fit`.

`propose` returns an `instruction` written for My Buddy ("A preview card is shown to the student…"). MCP replaces
it with: *"Kibo stored this as a preview. Nothing has changed. The student accepts or rejects it in Kibo, under
the bell."* The result also carries `review_url`, the web app's address from settings.

The same rules as the chat apply: an impossible change comes back with the engine's reason and the alternatives,
and a change turned down before says so (`rejected_before`). As in the chat, an earlier pending preview isn't
withdrawn by a new one; a preview made before the roadmap moved on can't be applied (`decide` checks its hash).

### Not exposed

| Tool | Why not |
| --- | --- |
| Accepting, rejecting, applying a proposal | Only the student, in Kibo. |
| `add_calendar_item` | It writes the calendar directly, without a preview. |
| `remember_this`, `forget_this`, memory search | Long-term memory is My Buddy's, under the `memory` consent scope. An outside model writing into it isn't covered by that consent. |
| `lighter` (lighter restart) | It belongs to the comeback flow on Home. Can be added later as a proposal tool. |
| Practice questions, checks, Interview Studio | Answer keys and marking guides must never leave the api, and answers must go through the grader. A later phase could expose question statements only. |
| Anything for admins | Admin data covers every student. |

## What gets built

### Phase 1: read-only (about a day)

| Piece | Where |
| --- | --- |
| Dependency `mcp` (pinned), after checking its tree | `apps/api/pyproject.toml`, `uv.lock` |
| Migration: `mcp_tokens` (`id`, `user_id` → users, `name`, `token_hash` unique, `scopes` text[], `created_at`, `last_used_at`) | `migrations/versions/0048_mcp_tokens.py`, `0049_mcp_tokens_delete_revoked.py` |
| Token routes: `GET`, `POST`, `DELETE /api/me/mcp-tokens[/{id}]`. `POST` returns the token once: `kibo_pat_` + 32 random bytes, URL-safe | `routes/mcp_tokens.py` |
| `tools.call(db, uid, name, args)` and `fit_json`, moved out of `chat.run_tool` | `api/tools.py`, `api/chat.py` |
| The server: list the tools a token's scopes allow, check the bearer token, call `tools.call`, return JSON text, map `ToolError` / `LookupError` / `TypeError` to an MCP error result | `api/mcp_server.py` |
| Mount at `/mcp` in `create_app`, and start the SDK's session manager in `lifespan` | `api/main.py` |
| Rate limit: 60 calls a minute per token, a Redis counter | `api/mcp_server.py` |
| Origin check: reject a request whose `Origin` header isn't in `CORS_ORIGINS` (guards against DNS rebinding from a web page) | `api/mcp_server.py` |
| Log line per call: token id, tool, ms, ok/error. Updates `last_used_at` | `api/mcp_server.py` |
| *Connected assistants* card: name, scope, create, copy once, list, revoke, and the snippet to paste into a client | `apps/web/src/components/assistants-card.tsx`, `lib/knows.ts` |

### Phase 2: proposals (about half a day)

| Piece | Where |
| --- | --- |
| Write tools behind the `propose` scope, the MCP instruction text and `review_url` | `api/mcp_server.py` |
| Bell row for each pending or impossible proposal from MCP | `api/mcp_server.py`, using the `buddy_notifications` insert from `proactive.py` |
| The bell shows *From your assistant* on these cards | `components/fork/notification-bell.tsx` |

### Phase 3: polish (optional)

| Piece | Where |
| --- | --- |
| Resources: `kibo://plan/current`, `kibo://mastery`, read-only views of the same data | `api/mcp_server.py` |
| Prompts: *weekly review*, *I missed some days*, *prepare for my exam on …* | `api/mcp_server.py` |
| `scripts/mcp_demo.py`: an MCP client that lists Kibo's tools and lets a LiteLLM model (the `LLM_*` variables) call them, for the demo video | `apps/api/scripts/mcp_demo.py` |
| A diagram in the architecture docs, and a README section *Kibo in your assistant* | `docs/architecture/architecture-diagrams.md`, `README.md` |

## Connecting a client

The README carries this, with the token from Profile → *Connected assistants*:

```json
{
  "mcpServers": {
    "kibo": {
      "url": "http://localhost:8080/mcp",
      "headers": { "Authorization": "Bearer kibo_pat_…" }
    }
  }
}
```

A client that only speaks stdio uses the `mcp-remote` bridge on the student's laptop. That runs outside the
compose project.

On the deployed site (`deploy/ec2`) the address is the site's own, `https://<APP_DOMAIN>/mcp`: the page is built
with an empty `VITE_API_URL`, so `MCP_URL` (`lib/knows.ts`) takes the page's origin, and Caddy sends `/mcp` to the
api next to `/api/*`. There, unlike the local compose setup, an assistant anywhere can reach it, and the token is
what keeps it out; the card says so instead of "only on this computer". Kibo still makes no outbound call.

## Tests

| Test | Checks |
| --- | --- |
| `tests/test_mcp_tokens_api.py` | A token is returned once and stored only as a hash; list shows no token; revoke works; an admin can't create one. |
| `tests/test_mcp_server.py` | No token, a wrong one or a revoked one gets 401. The tool list equals `READ_TOOLS` (+ the two buddy tools) for `read`, plus `WRITE_TOOLS` + `make_it_fit` for `propose`. A read token calling a write tool is refused. `get_plan` over MCP returns the same as `tools.get_plan`. A write tool stores a pending proposal and a bell row, and the student's plan version doesn't move. No tool name accepts or applies anything. A bad `Origin` is refused. The rate limit holds. |
| `tests/test_mcp_no_egress.py` | Run every read tool and a write tool with `socket.socket.connect` patched to fail for any address outside localhost and the compose services. Nothing should try. |
| `tests/test_chat_tool_calls.py` (existing) | Still passes after the dispatcher moves into `tools.call`. |

## Open for you to overturn

1. Write tools in the first version, or read-only until after the end-term demo?
2. Token lifetime: no expiry until revoked (simple), or 90 days?
3. Should the student's academic record (`get_record`) be exposed, or kept to the Kibo app?
4. Show MCP in the 3–5 minute demo video, or only in the README?

## What was built

Phases 1 and 2, on 6 Dec 2026. Phase 3 (resources, prompts, the demo script) is not built.

| Piece | Where |
| --- | --- |
| `mcp` 2.3.0, the official Python SDK. It pulls `opentelemetry-api`, but FastAPI's `standard` extra already brings the OpenTelemetry SDK and an OTLP exporter into the image, so the server drops the SDK's OpenTelemetry middleware (`server.middleware = []`) rather than rely on no exporter being configured | `apps/api/pyproject.toml`, `uv.lock` |
| `mcp_tokens` table; revoking deletes the row (0049 dropped the `revoked_at` column 0048 had) | `migrations/versions/0048_mcp_tokens.py`, `0049_mcp_tokens_delete_revoked.py` |
| Token routes, students only, at most 10 live tokens | `api/routes/mcp_tokens.py` |
| `tools.call`, `tools.PROPOSERS`; `fit_json` and `current_ids` moved from `chat.py` | `api/tools.py`, `api/chat.py` |
| The server: low-level `Server` with `on_list_tools` / `on_call_tool`, a stateless JSON-response session manager started in the app's lifespan, and the gate (Origin, token, 60 calls a minute) as a plain route at `/mcp` | `api/mcp_server.py`, `api/main.py` |
| Bell rows for pending previews (`family = 'mcp'`), left out of the buddy's daily cap; the bell offers no *Reply in chat* on them | `api/mcp_server.py`, `api/proactive.py`, `components/fork/notification-bell.tsx` |
| *Connected assistants* card on the Profile, between Account and Where you're logged in: list, connect (name, may suggest changes), the client config with the token shown once, revoke | `apps/web/src/components/assistants-card.tsx`, `lib/knows.ts`, `styles/profile.css` |
| Tests: 14, covering every row of the table under Tests above | `apps/api/tests/test_mcp_server.py` |

Where it differs from the plan:

- The SDK's own DNS-rebinding check (Host allow-list) is off; the gate checks `Origin` against `CORS_ORIGINS`, and
  every call needs a token anyway.
- The tests live in one file, `test_mcp_server.py`. The no-egress test patches Python sockets, so it catches Redis
  and any HTTP client (LiteLLM's included) but not libpq, which connects to Postgres from C.
- Only pending previews go to the bell. An impossible one has nothing to accept: the assistant gets the reason and
  the alternatives, and `make_it_fit` makes a new preview from them.
- Checked in a browser (headless Chromium, test database): connect an assistant, the token and config shown once,
  a `set_hours` call over MCP landing in the bell as a card, revoke, and the revoked token refused with a 401.
- Checked by hand: the SDK's own client connects over HTTP in both modes (`auto`, which negotiates 2026-07-28,
  and `legacy`), lists 38 tools with a propose token and calls them.
