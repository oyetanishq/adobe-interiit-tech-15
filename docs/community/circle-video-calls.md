# Study Together: group video calls in Study Circles

Status: **built** (branch `circle-video-calls`). It replaces the "coming soon" Study Together tab described in
[`docs/community/study-circles.md`](study-circles.md). This page describes what is built. [How we got here](#how-we-got-here)
covers how speech to text reached its current form (the first version used Whisper and was slow and inaccurate), and
[Changes from the first plan](#changes-from-the-first-plan) lists every other place the code differs from the
original plan.

## In short

Members of a circle schedule a call session. It shows up in every member's calendar. From 10 minutes before the start,
members can join a video call with chat (text only, no files), screen share and optional live captions. Each browser
transcribes **only its own microphone**, so every line of the transcript is already tied to a person and a time. When
the call ends, the api asks the model (through LiteLLM) for a summary, decisions and action items.

The parts, and how each rule is met:

| What | Where it runs | Rule |
|---|---|---|
| Video, audio, screen share | Our own LiveKit server (a compose service; a small VM when hosted) | No outside media service, no public STUN |
| Speech to text | Silero VAD and Moonshine (base) in each person's browser, in a Web Worker; model files served by our nginx | No audio leaves the browser; no CDN or model-hub downloads |
| Who said what, and when | Each browser sends `{seq, start_ms, end_ms, text}` for its own mic | Speaker labels come for free |
| Summary | The api calls LiteLLM | The only outbound call, which the rules allow |
| Decisions (topics, who an action item is for) | Code checks the model's output against our own data | The model reads and sorts; code decides |

## Running it locally

```sh
make up                                   # Postgres, Redis, Adminer and LiveKit (127.0.0.1:7880)
cd apps/web && pnpm run assets:speech     # once: Moonshine + Silero to public/models, ONNX runtime to public/ort (~70 MB)
make dev                                  # api :8080, web :5173
```

Without `assets:speech` the call still works; only "Transcribe me" fails ("Captions unavailable on this device"). The
web image runs the same script while it builds.

To call from another machine on the LAN, set `LIVEKIT_NODE_IP=<this machine's LAN IP>` and `LIVEKIT_BIND=0.0.0.0`,
and `LIVEKIT_PUBLIC_URL=ws://<LAN IP>:7880` for the api.

## Where the code is

| Part | File |
|---|---|
| Tables | `apps/api/src/api/migrations/versions/0036_circle_calls.py` |
| LiveKit tokens, webhook check, room service | `apps/api/src/api/livekit.py` |
| Join window, attendance, summary job | `apps/api/src/api/calls.py` |
| Endpoints and webhook | `apps/api/src/api/routes/circle_calls.py` |
| Calendar entries | `apps/api/src/api/routes/calendar.py` (`_circle_sessions`) |
| api tests | `apps/api/tests/test_circle_calls.py` |
| Study Together tab | `apps/web/src/pages/circles/together.tsx` |
| Call page (pre-join, stage, chat, people) | `apps/web/src/pages/call/index.tsx`, `stage.tsx`, `call.css` |
| Speech to text: worker, utterance cutting, text cleanup | `apps/web/src/pages/call/speech.worker.ts`, `segmenter.ts`, `caption-text.ts` |
| Microphone capture (16 kHz) and the React hook | `apps/web/public/audio/pcm-capture.js`, `apps/web/src/pages/call/transcriber.ts` |
| Model and runtime download | `apps/web/scripts/fetch-speech-models.mjs` |
| Cross-origin isolation of the call page | `apps/web/vite.config.ts`, `apps/web/nginx.conf`, `deploy/cloudrun/nginx.conf` |
| Tests for cutting and cleanup | `apps/web/tests/segmenter.test.ts` |

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Each member's browser"]
        UI["Call page<br/>React + livekit-client<br/>cross-origin isolated"]
        W["Speech worker<br/>Silero VAD + Moonshine base<br/>own mic only, 4 CPU threads"]
        UI -- "16 kHz frames, 32 ms" --> W
        W -- "live caption, finished line" --> UI
    end

    subgraph Stack["docker compose, or Cloud Run + a LiveKit VM"]
        NG["nginx (web)<br/>app, /models, /ort<br/>CSP, COOP/COEP on the call page"]
        API["api (FastAPI)"]
        LK["livekit<br/>media server"]
        DB[("Postgres")]
        RD[("Redis<br/>circle pub/sub")]
    end

    LLM["LiteLLM<br/>the configured model provider"]

    UI -- "HTTPS: sessions, token,<br/>chat, transcript lines" --> NG --> API
    UI -- "wss :7880 signalling" --> LK
    UI <-- "media: UDP 7882 / TCP 7881" --> LK
    UI <-- "data channel: chat, captions" --> LK
    UI -- "wss /circles/{id}/live<br/>session events" --> NG
    API -- "create/delete room,<br/>mint tokens" --> LK
    LK -- "webhooks: joined, left,<br/>room finished" --> API
    API --> DB
    API -- "publish events" --> RD
    API -- "summary only" --> LLM
```

The browser's Content-Security-Policy allows connections only to the page's own address, the api and our LiveKit
server (`connect-src`), and workers only from the page (`worker-src 'self' blob:`). CSP doesn't cover WebRTC media,
so LiveKit's own config keeps that local: `use_external_ip: false` means it never asks a public STUN server.

### Speech to text inside the browser

```mermaid
flowchart LR
    MIC["Mic track<br/>the one LiveKit publishes,<br/>echo cancelled"] --> AC["AudioContext at 16 kHz<br/>the browser resamples"]
    AC --> WL["AudioWorklet<br/>pcm-capture.js<br/>512-sample frames"]
    WL -- "frame + session time" --> Q

    subgraph Worker["speech.worker.ts, one queue in order"]
        Q["frame queue"] --> VAD["Silero VAD<br/>speech probability"]
        VAD --> SEG["segmenter.ts<br/>start above 0.5, stay above 0.3<br/>end after 0.9 s of silence<br/>keep 0.3 s before the start<br/>split at the quietest point by 12 s"]
        SEG -- "partial: last ~6 s,<br/>about once a second" --> ASR
        SEG -- "final: the whole utterance" --> ASR
        ASR["Moonshine base, 8-bit<br/>transformers.js on WebAssembly<br/>tokens capped by length"]
    end

    ASR -- "partial" --> CAP["Live caption, greyed<br/>mine + data channel"]
    ASR -- "final" --> CLEAN["caption-text.ts<br/>drop noise words, collapse loops"]
    CLEAN --> CAP2["Caption<br/>replaces the live one"]
    CLEAN --> UP["Transcript line<br/>POST segments every 5 s"]
```

- **Partials** are for watching, **finals** are for keeping: only finals go to the api and into the summary.
- A partial is skipped when the worker is more than ~0.25 s behind, or while the previous partial is still being
  paid for (it waits as long as that one took). A final is never skipped.
- More than ~8 s behind shows "Captions falling behind"; the transcript still catches up.

### Session lifecycle

```mermaid
stateDiagram-v2
    [*] --> scheduled: a member creates it
    scheduled --> scheduled: creator or owner edits
    scheduled --> cancelled: creator or owner cancels
    scheduled --> live: first person joins (from start − 10 min)
    live --> live: room empties before the planned end (a break)
    live --> ended: End for everyone, room finished after the planned end, or 30 min past the end
    scheduled --> ended: join window closes with nobody joining
    ended --> [*]
    cancelled --> [*]
```

### Joining a call

```mermaid
sequenceDiagram
    autonumber
    actor M as Member
    participant B as Browser
    participant A as api
    participant L as livekit
    participant R as Redis → circle websocket

    M->>B: Clicks Join (calendar chip or Study Together tab)
    B->>B: Call page reloads once if not cross-origin isolated
    B->>B: Pre-join: camera preview, devices, mic level, transcript consent
    B->>A: POST /circles/{id}/sessions/{sid}/token
    A->>A: Member? Not cancelled or ended? Inside the join window?
    A->>L: CreateRoom circle-{cid}-s{sid}, max 8
    A->>A: status = live, people row with consent
    A->>R: publish session event
    A-->>B: token, LiveKit url, server_time, transcribe
    B->>L: connect wss :7880, publish camera + mic
    L-->>A: webhook participant_joined
    A->>A: attendance: joined_at, in_since
```

### Transcript to summary

```mermaid
sequenceDiagram
    autonumber
    participant W as Speech worker (per member)
    participant B as Browser
    participant A as api
    participant L as livekit
    participant M as LiteLLM

    loop while speaking, unmuted, consent on
        B->>W: mic frames, 32 ms each
        W-->>B: partial (last ~6 s), about once a second
        B-->>L: live caption on the data channel
        W-->>B: final line after a 0.9 s pause, or a split by 12 s
        B-->>L: caption on the data channel
        B->>A: POST segments, batched every 5 s, keepalive fetch on leave
    end
    L-->>A: room finished after the planned end, or End for everyone
    A->>A: status = ended, wait ~10 s for the last lines
    A->>A: merge lines + chat in time order
    A->>M: summarise, in parts for long calls
    M-->>A: JSON: summary, decisions, action items, topics
    A->>A: keep only the circle's topics and members as owners
    A->>A: save summary, publish session event
    B->>A: the person named clicks Add to my calendar
```

## Data model

Migration `0036_circle_calls.py`.

```mermaid
erDiagram
    circles ||--o{ circle_sessions : has
    circle_sessions ||--o{ circle_session_people : "who joined"
    circle_sessions ||--o{ circle_session_messages : chat
    circle_sessions ||--o{ circle_session_segments : transcript
    circle_sessions ||--o| circle_session_summaries : summary

    circle_sessions {
        bigint id PK
        bigint circle_id FK
        bigint created_by FK
        text title "1 to 100"
        text agenda "max 1000"
        timestamptz starts_at
        int minutes "15 to 180"
        text status "scheduled, live, ended, cancelled"
        bool transcript_on
        timestamptz started_at
        timestamptz ended_at
    }
    circle_session_people {
        bigint session_id PK
        bigint user_id PK
        bool consent_transcript
        timestamptz joined_at
        timestamptz left_at
        timestamptz in_since "set while in the call"
        int seconds_in_call "adds up across rejoins"
    }
    circle_session_messages {
        bigint id PK
        bigint session_id FK
        bigint user_id FK
        text body "1 to 1000"
        timestamptz sent_at
    }
    circle_session_segments {
        bigint id PK
        bigint session_id FK
        bigint user_id FK
        int client_seq "unique with session and user"
        int start_ms "from started_at"
        int end_ms
        text text "1 to 2000"
    }
    circle_session_summaries {
        bigint session_id PK
        text state "running, done, failed, skipped"
        text summary_md
        jsonb decisions
        jsonb action_items
        jsonb topics
        int transcribed "people"
        int attended "people"
        text model
        text note
    }
```

## The plan, as built

```mermaid
flowchart LR
    P0["P0 LiveKit in compose"] --> P1["P1 Scheduling + calendar"]
    P1 --> P2["P2 Token + call screen"]
    P2 --> P3["P3 Chat"]
    P3 --> P4["P4 Speech to text<br/>first version: Whisper"]
    P4 --> P5["P5 Summary"]
    P5 --> P6["P6 Deploy, tests, docs"]
    P6 --> P7["P7 Speech to text, second version:<br/>measured, then Moonshine + Silero"]
```

All phases are done. P7 came from using P4 for real; it is described in [How we got here](#how-we-got-here).

### Phase 0: LiveKit infrastructure

- `docker-compose.yml` runs `livekit/livekit-server:v1.13.11`. Its config is the `LIVEKIT_CONFIG` env var (LiveKit
  reads it directly): port 7880, `rtc.tcp_port` 7881, `rtc.udp_port` 7882 (one UDP port for every call),
  `use_external_ip: false` (true would ask a public STUN server for our IP, which is egress), `node_ip` from
  `LIVEKIT_NODE_IP`, the key pair, the webhook to the api, and `empty_timeout` 300 s.
- `make up` starts it with the webhook pointed at the api on the host (`host.docker.internal`), for `make dev`.
- The api has `LIVEKIT_URL` (how the api reaches it), `LIVEKIT_PUBLIC_URL` (how browsers do), `LIVEKIT_API_KEY` and
  `LIVEKIT_API_SECRET`. Left empty, calls are off and the token endpoint answers 503.
- `apps/api/src/api/livekit.py` writes the HS256 tokens, checks webhook signatures (the token's `sha256` claim
  against the body) and calls the room service over Twirp (`CreateRoom`, `DeleteRoom`) with `httpx`. No LiveKit SDK.

### Phase 1: Scheduling and the calendar

`apps/api/src/api/routes/circle_calls.py`:

| Endpoint | Who | Notes |
|---|---|---|
| `GET /circles/{id}/sessions` | members | Upcoming and live first, then the last 20 past or cancelled |
| `POST /circles/{id}/sessions` | any member | Not in the past, at most 90 days ahead, 15 to 180 minutes, no overlap with another scheduled or live session |
| `PATCH /circles/{id}/sessions/{sid}` | creator or circle owner | Only while scheduled and not yet open |
| `DELETE /circles/{id}/sessions/{sid}` | creator or circle owner | Soft cancel: members see "Cancelled" instead of it vanishing |
| `GET /circles/{id}/sessions/{sid}` | members | Detail: who came, summary, transcript (without people you've blocked) |

- Every change publishes `{"type": "session", "id": sid}` on the circle's channel (Redis → `/circles/{id}/live`), so
  open tabs update at once.
- **Calendar:** sessions are **not** copied into calendar items. `GET /calendar` adds `circle_sessions` to each day,
  worked out from the student's circles and shown in the student's timezone. Edits, cancels and leaving a circle
  then show up with nothing to keep in sync. A call's chip opens the call page when Join is open, otherwise the
  Study Together tab.

### Phase 2: Joining and the call screen

`POST /circles/{id}/sessions/{sid}/token` is the only gate:

- the caller is a member and the session is not cancelled or ended;
- now is between `starts_at − 10 min` and the planned end `+ 30 min`;
- the token: identity `str(uid)`, the display name, room `circle-{cid}-s{sid}`, valid for 2 hours;
- allowed sources: `camera`, `microphone`, `screen_share`, `screen_share_audio`, plus data (chat, captions) and the
  person's own attributes (raise hand). Nothing for files.

The first join sets the status to `live`. "End for everyone" (creator or owner) ends the session and deletes the
room. The webhook keeps attendance (`participant_joined`, `participant_left`); `room_finished` ends the session only
after the planned end, so everyone dropping off for a minute is a break, not the end.

Frontend: `livekit-client` and `@livekit/components-react` hooks with our own styles, on a lazy-loaded page
(`/study-circles/:id/call/:sid`), so the rest of the app doesn't carry LiveKit or speech to text.

1. **Study Together tab:** live and open sessions with Join, coming-up sessions with a countdown to when Join opens,
   past sessions with their summary. Plan and edit in a dialog: title, start, length, agenda, transcripts allowed.
2. **Before joining:** camera preview, camera and mic choices, a mic level meter, camera and mic toggles, and
   **"Transcribe my voice"**, off until the person turns it on.
3. **In the call:** a grid that picks the column count giving the biggest 16:9 tiles; a ring around whoever is
   speaking; mute and weak-connection icons; a focus layout while someone shares a screen; controls for mic, camera,
   screen, raise hand, captions, "Transcribe me", chat, people, Leave and End for everyone; elapsed time, minutes
   left, a "Reconnecting…" banner and a 5-minute warning.

### Phase 3: Chat

- Messages go through **our api** (`POST .../messages`): stored and length-checked; messages from people you've
  blocked are hidden. They are also sent on the LiveKit data channel so they appear at once.
- Someone joining late loads earlier messages with `GET .../messages`. Plain text only. Chat goes into the summary.

### Phase 4: Speech to text in the browser

See the [pipeline diagram](#speech-to-text-inside-the-browser). The pieces:

- **Models:** `onnx-community/moonshine-base-ONNX` (8-bit encoder and decoder, ~63 MB) and
  `onnx-community/silero-vad` (2 MB), run by `@huggingface/transformers` on WebAssembly. Downloaded at image build
  time by `scripts/fetch-speech-models.mjs` and served from `/models/`, with onnxruntime's files under `/ort/`.
- **Egress traps:** both libraries download from the internet by default. The worker turns that off:

  ```ts
  env.allowRemoteModels = false;   // otherwise it fetches models from huggingface.co
  env.localModelPath = "/models/"; // served by our nginx
  // otherwise the runtime loads from cdn.jsdelivr.net (transformers.js uses the "asyncify" build, CPU included)
  env.backends.onnx.wasm.wasmPaths = { mjs: "/ort/ort-wasm-simd-threaded.asyncify.mjs", wasm: "/ort/ort-wasm-simd-threaded.asyncify.wasm" };
  ```

- **Threads:** WebAssembly threads need shared memory, which needs a cross-origin isolated page. The call page, and
  the scripts, models and worker it loads, are sent `Cross-Origin-Opener-Policy: same-origin` and
  `Cross-Origin-Embedder-Policy: credentialless` (Vite in dev, both nginx configs in the image). Only the call page:
  the rest of the app may show other sites' images. Opening a call from inside the app keeps the previous page's
  document, so the call page reloads itself once; its links out do a full page load. The worker uses up to 4
  threads (half the cores), or 1 where the page isn't isolated (Safari doesn't support `credentialless`).
- **Cutting** (`segmenter.ts`, tested on its own):

  | Setting | Value | Why |
  |---|---|---|
  | Start / keep going | probability ≥ 0.5 / ≥ 0.3 | A dip mid-word doesn't end anything |
  | End | 0.9 s below 0.3 | Thinking pauses at commas run to ~0.7 s; ending after 0.7 s cut sentences in two |
  | Lead-in | 0.3 s before the start | The first word isn't clipped |
  | Tail | 0.2 s after the last speech | The last word isn't clipped |
  | Shortest | 0.25 s of speech | A cough or a click is dropped |
  | Longest | 12 s, cut at the quietest frame of the last 4 s | Longer audio is slow and makes the model loop |
  | Live caption | about once a second, the last ~6 s, starting at the quietest frame of its first second | Bounded cost; starts between words |

- **Text:** the model's output is capped at ~6.5 tokens per second of audio, so it can't run on. `caption-text.ts`
  drops noise written as words (`[music]`, `(laughs)`, a lone "you") and collapses a phrase the model loops on.
- **Out:** finished lines go to the api every 5 s (`POST .../segments`; the rest with a keepalive fetch when the
  page closes). Retries are safe: `(session_id, user_id, client_seq)` is unique, and `client_seq` is kept in
  `localStorage` so a reload doesn't reuse numbers. Captions go to the others on the data channel.
- **Timestamps:** the token response carries the server's time; the browser works out its clock offset, so
  `start_ms` counts from `started_at` the same way for everyone.
- **Rules:** muted, no consent, or transcripts off for the session means nothing is transcribed. No audio is ever
  uploaded, only text.

### Phase 5: Summary

- **When:** "End for everyone", or `room_finished` after the planned end, or the join window closing. After ~10 s
  for the last lines. Claimed once in the database, so it never runs twice; `POST .../summary` retries a failed one.
- **Input:** lines and chat merged in time order as `[mm:ss] Name: text`. Long calls are summarised in parts first.
  The model is told the transcript is data, not instructions.
- **Output** (JSON through LiteLLM): summary, decisions, action items `{who, what, due}` and topics. Code keeps only
  topics from the circle's own catalogue, owners who are members, and real dates.
- **Where it shows:** the session in Study Together → Past sessions: summary, decisions, to-dos with "Add to my
  calendar" (for the person named, or anyone when nobody is), topics, who came and for how long, and the transcript
  (the circle owner can delete it; the summary stays). It says how many people were transcribed ("1 of 2 people").
- No LLM configured, or nothing said or written: the state is `skipped`.

### Phase 6: Deploying, testing

**Hosted.** Cloud Run takes no UDP, so LiveKit runs on a small VM behind TLS at `wss://lk.<domain>`. The deploy
passes `LIVEKIT_URL`, `LIVEKIT_PUBLIC_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` (`deploy/cloudrun/`, the
GitHub workflow); the web container's CSP gets the LiveKit address from `CSP_CONNECT_SRC`.

**Tests:**

- api (`test_circle_calls.py`, 14): tokens and tampering, webhook signatures, room names, the join window, overlaps,
  permissions, transcript order, chunking, the summary with a stubbed model (dropping a made-up topic and a
  non-member owner), and calendar entries.
- web (`segmenter.test.ts`, 9): commas don't cut, real pauses do, the first word is kept, coughs are dropped,
  monologues split at a dip with nothing lost, live captions stay short, model loops are collapsed.
- In a browser: two headless Chromiums with fake cameras (one with a recorded voice as its microphone): both join and
  see each other, chat, raise hand, screen share, live captions reach the other person, finished lines reach the
  transcript, "End for everyone", and a correct summary with a to-do. **Every request went to localhost.**

Not checked automatically: real cameras and microphones, Safari and Firefox, and the hosted VM.

## How we got here

The first version (P4) passed the browser test, but in real use captions were slow, got words wrong, and cut
sentences in the middle. This is how speech to text was reworked.

```mermaid
flowchart TD
    A["First version: Whisper base.en, 8-bit,<br/>one thread, loudness detector, 15 s cap"] --> B["Reported: slow, wrong words,<br/>cut mid-sentence"]
    B --> C["Built a benchmark: 9 sentences, 2 voices,<br/>played in real time, clean and hard"]
    C --> D["Whisper, hard audio: 19% wrong words,<br/>5 of 9 sentences cut, 4.5 s delay"]
    D --> E["Found the causes"]
    E --> F["Weighed the options:<br/>Moonshine base chosen"]
    F --> G["Moonshine + Silero VAD + 4 threads:<br/>7.7%, 1 cut, 1.1 s"]
    G --> H["End after 0.9 s, not 0.7 s:<br/>0 cuts"]
    H --> I["8-bit encoder, not full precision:<br/>6.7%, a quarter of the size, WebGPU dropped"]
    I --> J["Real call test, nonstop speech:<br/>no finished lines, worker fell behind,<br/>model looped on long audio"]
    J --> K["Live captions over the last 6 s only,<br/>skip one while the last is paid for,<br/>12 s cap, collapse loops"]
    K --> L["Final: 6.7% wrong, 1.3 s median,<br/>0 cuts, keeps up with nonstop speech"]
```

### 1. Measuring it

A fixed benchmark rather than impressions: nine sentences from a study call (graphs, complexity, heaps, a to-do),
spoken by macOS's Indian English (Rishi) and US English (Samantha) voices, 1.5 s apart, fed through the pipeline at
real-time speed in headless Chrome on an Apple Silicon MacBook's CPU. For each sentence it records how many pieces
it came back in (ideally 1), the delay from the end of the sentence to its finished text, the delay to the first
caption, and the word error rate overall.

Two versions of the audio:

- **Clean:** the voices as recorded, with faint noise so silence isn't digital zero.
- **Hard:** slower speech, thinking pauses inside sentences (0.45–0.55 s, at commas and mid-phrase), the voice at a
  third of the volume, over hiss and a low rumble like a fan.

The clean version was too easy: Whisper got 5.6% of words wrong and cut nothing, which didn't match what was
reported. The hard version reproduced it: **19% wrong, 5 of 9 sentences cut or run together, one lost entirely**,
with captions 7–18 s after a sentence started.

### 2. Why the first version was slow and wrong

| Cause | Effect |
|---|---|
| Whisper's encoder always processes 30 s of audio, padding shorter clips | A 2 s sentence cost as much as a 30 s one |
| One CPU thread (the page wasn't cross-origin isolated, so no shared memory) | Each clip took ~4.5 s; with three clips waiting, the oldest was dropped |
| Text only after the utterance ended | Nothing on screen while someone talked |
| A loudness detector with a fixed hang time | Quiet syllables and thinking pauses ended the utterance mid-sentence; noise started false ones |
| Both halves of Whisper at 8 bits, and the small `base` model | More misheard words, worse on accents and noise |
| Resampling to 16 kHz by averaging samples | Distorted audio from 44.1 kHz microphones (common on Bluetooth headsets) |

### 3. Options weighed

| Option | Verdict |
|---|---|
| **Moonshine base in the browser** | **Chosen.** Built for live speech on the device; its cost follows the clip's length; accuracy near Whisper `small` at the size of Whisper `base`. Same no-egress story |
| WebGPU for Whisper or Moonshine | Not needed: the CPU on 4 threads already gives ~1.3 s. It would add ~150 MB of files and a path we couldn't test on the target laptop |
| A bigger Whisper (`small.en`, `distil-small.en`) | ~250 MB per browser, and still pays for 30 s per clip |
| faster-whisper on our own server, listening to each LiveKit track | Better on weak devices, but audio would leave the browser, against what the join screen promises, and it needs real CPU or a GPU next to LiveKit |
| The browser's own speech recognition (Web Speech API) | No: in Chrome it sends the audio to Google |

### 4. Each change and its result (hard audio)

| Step | Change | Wrong words | Sentences cut | Finished line after the sentence (median) |
|---|---|---|---|---|
| 0 | Whisper base, the first version | 19% | 5 of 9 | 4.5 s |
| 1 | Moonshine base (full-precision encoder), Silero VAD, 4 threads, 16 kHz by the browser, end after 0.7 s | 7.7% | 1 of 9 | 1.1 s |
| 2 | End after 0.9 s of silence | 7.7% | 0 of 9 | 1.8 s |
| 3 | 8-bit encoder (20 MB instead of 81 MB) | 6.7% | 0 of 9 | 1.7 s |
| 4 | Live captions over the last 6 s, 12 s cap, loop cleanup | 6.7% | 0 of 9* | 1.3 s |

\* The one 17 s sentence now comes back as two lines, split at a pause, by design.

The first caption appears ~0.8 s after someone starts speaking from step 1 on (Whisper: 7–18 s). Step 3 settled the
size: the 8-bit encoder was as accurate as the full one on this audio, at a quarter of the download, so the total is
~69 MB (Whisper's was ~80 MB). On the clean audio the final version gets 8.2% wrong (Whisper 5.6%): about the same
within a few words, but 3–4 times faster.

### 5. What the real call test caught that the benchmark didn't

The benchmark has pauses between sentences. In the two-browser call test, the fake microphone loops a recording with
no gaps, which is like someone talking nonstop. There the new pipeline wrote no finished lines at all, and the
caption read "1.":

- **The worker fell behind.** Each live caption re-transcribed the whole utterance so far. Past ~15 s of audio that
  took ~2 s, while only 1 s of new audio arrived, so the queue grew without end and the final never came.
- **The model looped** on long audio ("we visit every name, we visit every name, …").

The fixes: a live caption covers only the last ~6 s, starting at a quiet frame so it begins between words; a live
caption is skipped while the previous one is still being paid for (never a final); utterances are split by 12 s at
the quietest point; and the text cleanup collapses a phrase repeated in a row (3+ words twice, or 2 words three
times; a word said twice, like "very very", is kept). After that, finished lines arrived within ~0.3 s of each split
during nonstop speech, and the call test passed with a correct transcript and summary.

### 6. Other things the browser tests caught

| Found | Fix |
|---|---|
| The page went blank 2 s after joining: Vite found transformers.js late and reloaded the page mid-call | Pre-bundle the call's libraries when the dev server starts (`optimizeDeps`) |
| `livekit-server:v1.9` was an old tag | Pinned to `v1.13.11`, the current release |
| The camera restarted ~44 times a second before joining (264 opens in 6 s), so the preview stayed blank: `usePreviewTracks` reopens the camera when its callback changes, and an inline callback changed on every render of the mic meter | A stable callback (`useCallback`): 1 open (2 in React's dev mode) |
| pnpm wouldn't build: two dependencies' install scripts weren't approved | `pnpm-workspace.yaml` turns both off (onnxruntime-node's would download Node binaries the browser never uses) |

## Changes from the first plan

| First plan | Built | Why |
|---|---|---|
| `livekit-api` Python package | Tokens, webhook check and two room calls written by hand in `livekit.py` with `httpx` | ~150 lines instead of a dependency that pulls in protobuf and aiohttp |
| `deploy/livekit/livekit.yaml` | The `LIVEKIT_CONFIG` env var in `docker-compose.yml` | One file fewer; compose fills in the node IP and webhook URL |
| nginx passes `/rtc` to LiveKit | The browser connects straight to `LIVEKIT_PUBLIC_URL`, named in the CSP | LiveKit's media ports are separate anyway, and Cloud Run can't reach a VM's private port |
| `room_finished` ends the session | Only after the planned end; before that it's a break | Everyone dropping off for a minute shouldn't end the call |
| Summary posted to the circle feed | Shown on the session only | A feed post with no author shows as "Former member" |
| "Add to my calendar?" through propose → decide | A button on the to-do, for the person named | Nothing is written without that click, which is what propose → decide was for |
| `sendBeacon` on leave | `fetch(..., {keepalive: true})` on `pagehide` | `sendBeacon` can't send the JSON content type the api expects |
| Whisper base, WebGPU where available | Moonshine base, 8-bit, CPU on up to 4 threads | [How we got here](#how-we-got-here) |
| Silero via `@ricky0123/vad-web` | Silero run by transformers.js in the same worker | No second runtime; one queue for detection and transcription |
| A full CSP (`default-src`, `script-src`) | `connect-src` and `worker-src` only | Locks down where the page can connect, which is the egress rule, without auditing every script and style the app already loads |
| (not planned) | Live captions, cross-origin isolation of the call page, `in_since`, `client_seq` in `localStorage`, loop cleanup | Found while building and testing |
| Optional bell reminder 10 minutes before | Not built | The calendar already shows the call with a Join chip |

## Decisions

| Decision | Choice |
|---|---|
| Who schedules | Any member. Only the creator or the circle owner edits or cancels. |
| Repeating sessions | Not in v1. |
| Transcription | Opt-in per person, off by default. People who have not opted in are not transcribed. |
| Keeping transcripts | Kept with the session. The circle owner can delete a transcript; the summary stays. |
| Speech to text | In each browser, its own mic only (Moonshine base, Silero VAD). No audio leaves the browser. |
| File sharing in chat | Not now. |
| Where media goes | Only our LiveKit server. |
