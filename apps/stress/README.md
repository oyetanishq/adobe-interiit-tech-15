# Stress tests

Load, race and outage tests for Kibo, with k6 and a few Python scripts. The plan, the pass rules and the results
are in [`docs/stress-testing/README.md`](../../docs/stress-testing/README.md).

Everything runs on its own compose project, `kibo-stress`, with its own volumes and ports. It never touches the dev
database or the deployed server, and it uses a fake model (`fakellm/`), so a run costs no tokens.

| Service | Address |
| --- | --- |
| api | http://127.0.0.1:18080 |
| fake model | http://127.0.0.1:19000 (`/_control`, `/_stats`, `/_reset`) |
| Postgres | 127.0.0.1:15432 (buddy / buddy) |
| Redis | 127.0.0.1:16379 |

## Needs

Docker, [k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) (`brew install k6`) and `uv` (for the race scripts).

## Run

```sh
cd apps/stress
make up            # build and start the stack, write k6/users.json (the seeded students with a roadmap)
make smoke         # S0: one student through every flow; must pass before anything else
make load          # everything below, one after the other (about 35 minutes)
make down          # stop it (the data stays); `make reset` wipes it back to the seed
```

Or one test at a time:

| Target | Test | Takes |
| --- | --- | --- |
| `make l1` | L1 page loads at 10, 50, 100 and 200 students at once | 5 min |
| `make l2` | L2 chat turns with a model that answers at once, at 5, 20, 50 and 100 | 5 min |
| `make l3` | L3 the same with a realistic model (1.5 s to the first word, 60 words a second) | 5 min |
| `make l4` | L4 ask for a change of hours, accept the preview, reload the roadmap, 20 students | 2 min |
| `make m1` | M1 MCP rate limit: 80 calls in a minute on one token | 1 min |
| `make f2` | F2 the model refuses connections while others load pages | 1 min |
| `make f3` | F3 the model never answers | 3 min |
| `make races` | R1 one proposal accepted 50 times at once; R2 two proposals on one version accepted at once | 1 min |
| `make workers4` / `make workers1` | restart the api with 4 or 1 uvicorn processes (the image runs 1) | |

Each run writes to `results/<date>-<commit>/` (or `RUN=<name>`): k6's summary JSON per test, the race results, and
`info.txt` with the machine, commit and settings. `python3 collect.py results/<run>` prints them as one table.
`results/` is not committed; the numbers that matter are copied into the plan.

## Files

```text
compose.yml          the stack: db, redis, the fake model, the api (API_WORKERS, PG_MAX_CONNECTIONS)
fakellm/server.py    the fake OpenAI-compatible model: answers each kind of model call, set its speed and failures at run time
k6/lib/common.js     logging in, the pages a visit loads, reading a chat turn's events, setting the fake
k6/scenarios/        s0_smoke, l1_pages, l2_chat (L2 and L3), l4_accept, m1_mcp, f_outage (F2 and F3)
races/               common.py, r1_double_accept.py, r2_two_proposals.py
collect.py           one table from a run folder
```

## Things that bite

- **k6 clears cookies after every iteration** unless `noCookiesReset: true`; without it every request after the
  first is logged out. Every scenario sets it.
- **Don't pause exactly 5 s between requests**: uvicorn closes an idle connection after 5 s, and k6 reusing it at
  that moment gets an empty reply (status 0, EOF).
- **Warm up after a restart.** The first requests load the knowledge base and the question bank; `make l1` and the
  others run the smoke test first (`make warm`).
- **Only 20 seeded students have a roadmap**, so at 200 users ten virtual users share each student. Page loads
  don't mind; L4 uses at most 20 users so each changes only their own plan.
- **The race scripts refuse any database but the stack's** (port 15432).
