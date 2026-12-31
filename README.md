# Stories

[![CI](https://github.com/klwy9768/stories/actions/workflows/ci.yml/badge.svg)](https://github.com/klwy9768/stories/actions/workflows/ci.yml)

**English** | [Chinese (Simplified)](README.zh-CN.md)

A **self-hosted multi-persona AI chat app**: Flutter client + FastAPI backend.

Characters can chat one-on-one, join group chats, post to a Moments feed, and reach out on their own.
The backend adds long-term memory with vector retrieval, emotion-aware TTS with caching, multi-provider
model routing (DeepSeek / Doubao / MiniMax / xAI), an admin console, and server-hosted mini apps
(weather, ledger, todo, anniversaries, radio, balance). Security and data protection are treated as
first-class design goals — see [Security & data protection](#security--data-protection).

> This repository is **framework code**: it contains no user data, model keys, signing keys, or third-party art assets.
> Character personas and prompts are configured by the operator in the admin console (only three short fictional demo chats are included for the offline `DEMO=true` preview).

**All built-in prompts have been compliance-reviewed.** You may modify them for your own use, but you
must comply with local laws; all consequences of modification and use are borne by the user.

**The UI and interaction model are deliberately WeChat-inspired** — conversation list, chat bubbles,
Moments, mini apps, emoji panel, WeChat green, and more. See
[UI & Interaction](#ui--interaction-wechat-inspired). This project is **not affiliated with Tencent or WeChat** in any way.

**Author**: Liu Chenyu · [github.com/klwy9768/stories](https://github.com/klwy9768/stories)

**Runs on a single 1-core / 1.5 GB server with 5 GB of disk** — no GPU, Redis, message queue, or vector database. The database is one SQLite file.

**Prebuilt APK**: no prebuilt Android APK is distributed in this repository (to avoid shipping a token inside an APK); build from source with the steps below (the client ships no bundled token).

---

## Features

| Module | Capability |
|---|---|
| Direct chat | Multi-persona dialogue, streaming polling, multi-bubble replies, voice/image/video/stickers, `[wait:N]` to simulate stepping away |
| Group chat | Multiple characters per group, a decision model picks who speaks and whether to speak, character-to-character chatter, dead-chat revival, quiet hours |
| Moments | Characters post automatically, comment, reply, and like |
| Proactive messages | Characters start a conversation after a period of silence (timing and topic chosen by a model) |
| Long-term memory | Automatic ingestion, hybrid vector + keyword retrieval, time decay, reranking, proactive recall, forgetting curve |
| Voice | TTS with 8 emotions and voice tuning, mixed text/voice delivery, quota control, content-hash cache; user voice uploads validate audio headers, enforce independent rate limits and delete temporary files when nothing is sent; speech-to-text uses DeepSeek ASR (`/v1/tools/asr`) with local ffmpeg WAV normalization and automatic fallback to the multimodal transcription chain |
| Media | Image/video generation, image captioning, video understanding, speech transcription (DeepSeek ASR first, multimodal fallback) |
| World state | Shared public events across characters (prevents contradictory knowledge) + backend-only AI location on a point-and-line map |
| Mini apps | Server-hosted HTML apps (weather/ledger/todo/anniversary/radio/balance), per-app scoped tickets, quota-limited KV/event storage, no app release needed |
| Admin console | Characters, messages, groups, Moments, memory, settings, logs |
| Security & data safety | Fail-closed admin login lock (administrators locked out too), 12h scoped tickets, upload structure/quota checks, request size limits, SSRF guard, CSP/XFO/nosniff, secrets never stored in source/SQLite — [details](#security--data-protection) |
| Operations | Daily/weekly/monthly backups, object-storage archive, restore drills, upstream failure degradation |

---

## Tiny footprint, tiny bill

This project deliberately **avoids heavy infrastructure**: no Redis, no message queue, no vector database,
no GPU. The database is a single SQLite file.

| Resource | Minimum | Recommended | Notes |
|---|---|---|---|
| CPU | **1 core** | 2 cores | Single process + thread pool; most time is spent waiting on model APIs |
| RAM | **1.5 GB** | 2 GB | ~1 GB measured with long-term chat; grows with the number of characters |
| Disk | **5 GB** | 20 GB+ | Image ~290 MB (includes ffmpeg for voice transcription); OS + Docker ~2 GB; chat media grows with use |
| Database | none (SQLite built in) | — | No separate MySQL / PostgreSQL |
| Cache | none | — | In-memory cache + local file cache |
| GPU | not needed | — | Every model is called over an API |
| Extra services | none | object storage (optional) | Only for backup archives |

**Cost reference**:

- A 1-core / 1.5 GB VPS with 5 GB of disk is enough; typical price is around **$2–5 / month**, and some providers offer free tiers;
- The main cost is **pay-per-use model APIs** — idle means no charge;
- Backups can go to object storage for cents per month;
- No database, cache, or GPU bills.

In short: **the cheapest cloud server plus pay-as-you-go APIs is all it takes to run this long-term.**

---

## Long-running behavior

A real one-hour sample from a 2-core / 1.8 GB server under normal chat load (long polling included).
The data comes from **long-term real usage**, not a stress test or an empty database.

| Metric | Observed | Notes |
|---|---|---|
| CPU | 2–3%, peak < 8% | Chat barely moves it; most time is spent waiting on model APIs |
| Memory | ~950–1000 MB total, flat | The app itself is ~500 MB; the rest is Docker, cloud agents, and the OS |
| Network | inbound peaks ~7 Kbit/s, outbound ~2 Kbit/s | Small periodic traffic from long polling |

![Long-running monitoring: CPU, memory, network](docs/images/long-run-monitoring.jpg)

*One hour of CPU, memory, and network monitoring under normal chat load (long polling included).*

**Where the memory goes**: app ~500 MB (about 150 MB of it is knowledge/memory vector caches),
Docker ~190 MB, cloud security/monitoring agents ~150 MB, OS and nginx ~150 MB.

**More characters, more memory**: each character with ~900 knowledge chunks adds roughly 30–50 MB
of resident memory. This scale fits comfortably in 1.5–2 GB; for significantly more characters,
budget around 50 MB per character.

This is the **typical state for long-term personal chat use** — CPU and memory stay flat, chat adds
very little variance, and nothing creeps upward over time. These numbers come from a real deployment,
not a stress test; they do not apply to high-concurrency or multi-user scenarios (see
[Commercial and multi-user use](#commercial-and-multi-user-use-important)).

---

## UI & Interaction: WeChat-Inspired

The client deliberately imitates WeChat's visuals and interaction patterns so users need zero learning time.

| WeChat element | Implementation here |
|---|---|
| Conversation list: pinning, unread dots, last message and time | `app/lib/main.dart` home list |
| Chat bubbles, time separators, voice bars, long-press menu | `app/lib/pages/chat_page.dart` |
| Emoji panel: category tabs, search, recent, backspace | `app/lib/emoji_panel.dart` + `emoji_data.dart` |
| Moments: 9-grid images, likes, comments, replies | `app/lib/pages/moments_page.dart`, `character_moments_page.dart` |
| Mini-app center: search, recently used, my apps | `app/lib/miniapps/miniapps_page.dart` |
| WeChat green `#07C160`, four bottom tabs, white card groups | `app/lib/main.dart` theme |
| Album / camera pickers | Open-source `wechat_assets_picker`, `wechat_camera_picker` |
| Mini games: jump, 2048, match-3, shooter | `app/lib/games/` |
| Contact-style "chat-only friends" and "group chats" entries | `app/lib/main.dart` |

**Boundaries**:

- This project is **not** an official Tencent or WeChat product and has **no affiliation** with Tencent;
- No proprietary WeChat assets are used: icons are drawn in code (`app/lib/wechat_icons.dart`),
  images come from the open-source packages below or from the operator;
- "WeChat" is a trademark of Tencent; it appears here only to describe the **design reference**;
- The app presents itself as **Stories** (launcher label, title bar, first tab is "Chat"), never as "WeChat";
- The imitation covers interaction habits and layout only, not WeChat's protocols, account system,
  or any closed-source implementation.

---

## Architecture

```
┌─────────────────────────────┐
│      Flutter App (Android)  │
│  Chat / Groups / Moments /  │
│         Mini apps           │
└──────────────┬──────────────┘
               │ HTTPS  X-App-Token
┌──────────────▼──────────────┐
│            nginx            │  TLS termination, /admin Basic auth, reverse proxy
└──────────────┬──────────────┘
               │ 127.0.0.1:8001
┌──────────────▼──────────────────────────────────────────┐
│                FastAPI (single process + thread pool)   │
│                                                         │
│  main.py      routes / message queue / group scheduling │
│               / Moments / admin API                     │
│  ai.py        model routing / system prompts / groups   │
│               / proactive messages / decisions          │
│  memory_kb.py ingestion · hybrid retrieval · decay      │
│  media.py     TTS / image / video / vision / transcribe │
│  news.py      news fetch & cleaning                     │
│  knowledge.py KB chunking · vectors · rerank            │
│  db.py        SQLite (WAL) data layer                   │
└──────────────┬──────────────────────────────────────────┘
               │
    ┌──────────┴───────────┬───────────────┬──────────────┐
    ▼                      ▼               ▼              ▼
 SQLite                local media      DashScope      DeepSeek / Doubao /
 stories.db        media/ uploads/   vectors + rerank  MiniMax (voice/video)
```

**Design choices**: one machine, one process, SQLite — simple enough to operate and replace.
Every external dependency is swappable: models go through the unified `ai._call_model` routing layer,
and storage uses local directories. Voice transcription normalizes uploaded audio (e.g. the app's
`.m4a`) to 16 kHz mono 16-bit PCM WAV with ffmpeg inside the container, sends at most 110 s chunks to
DeepSeek `/v1/tools/asr`, and falls back to the previous multimodal transcription chain on any failure
or unsupported/long audio.

---

## Repository layout

```
backend/                 Backend
├── main.py              FastAPI entry: routes, message loop, group/Moments scheduling, admin API
├── ai.py                Model calls and all prompts: system prompt, groups, proactive, memory, segmentation
├── db.py                SQLite layer (schema, characters/messages/groups/Moments/settings/memory)
├── memory_kb.py         Long-term memory: ingestion rules, embeddings, hybrid retrieval, decay, forgetting
├── media.py             TTS, image/video generation, image captioning, video understanding, transcription
├── knowledge.py         Knowledge base: chunking, embeddings, rerank, two-tier retrieval
├── world_graph.py       AI location (fold world): place graph, movement, travel decisions
├── netguard.py          Outbound SSRF guard: public-IP check, pinned-IP connection, redirect revalidation, size caps
├── news.py              News: search, fetch, body cleaning
├── mailer.py            Optional email notifications (SMTP, off by default)
├── mini_balance.py      Mini-app backend: provider balance queries
├── mini_weather.py      Mini-app backend: weather
├── parser.py            Text parsing helpers
├── logger.py            Logging (file + in-memory ring buffer, secret redaction)
├── secrets_cfg.py       Secret loading (env vars override local JSON secret files)
├── admin/index.html     Admin console (single page)
├── miniapps/            Mini apps (HTML + JS, server-hosted)
└── test_*.py            Regression tests

app/                     Flutter client
├── lib/
│   ├── main.dart        Entry point and home
│   ├── api.dart         HTTP wrapper, URL tickets
│   ├── secrets.dart     Access token (injected via --dart-define, empty by default)
│   ├── local_db.dart    Local cache
│   ├── pages/           Chat, groups, Moments, memory, settings…
│   ├── miniapps/        Mini-app WebView container
│   └── games/           Built-in mini games
├── android/             Android project (signing config is yours to create)
└── pubspec.yaml
```

---

## Message lifecycle

1. App calls `POST /api/chat/send` (with `X-App-Token`)
2. `main.chat_send()` stores the user message → enqueues a `pending_tasks` job
3. The background loop `_process_one()` picks it up:
   - `ai.build_system()` assembles the system prompt (static rules first, dynamic blocks next, time block last)
   - `memory_kb.retrieve()` fetches long-term memories → injected as "important things you remember"
   - Extra instructions: web search results, reminder plugin (off by default, needs prompts), etc.
   - `ai._call_model()` routes to the right provider (DeepSeek / Doubao / xAI)
4. `ai._parse_model_reply()` parses the JSON: `reply` / `photo_prompt` / `voice` / `sticker` / `video_prompt` / `group_msg`
5. `main._dispatch_reply()` fans out: text to the segment queue, photos/videos to media generation
6. `ai.split_segments()` splits the reply into multiple bubbles (model + rule fallback)
7. Each bubble is written to `pending_tasks`; the app picks them up via `/api/chat/messages?wait=true`
8. Memory is ingested asynchronously: `memory_kb.index_scope()` decides → embeds → persists

---

## Memory system

| Stage | Implementation |
|---|---|
| Ingestion | A judge model filters "completely worthless" messages → batch embeddings → base64 float32 stored in `vectors/` |
| Retrieval | Optional query expansion → cosine similarity ∪ Chinese bigrams → time decay → rerank (when candidates ≥ threshold) → Top-N |
| Isolation | Direct-chat and group memories use separate scopes; group chat never sees private memories |
| Proactive recall | A scheduled job brings old memories back at suitable moments |
| Forgetting | Memories older than `forget_days` with low weight decay and are cleaned up |

Dependencies: `qwen3.7-text-embedding` (vectors) + `qwen3-vl-rerank` (rerank), both replaceable.

---

## Group chat

```
User group message → is it worth replying to? (deterministic rules + decision model)
                   → who should answer? (per-character probability)
                   → generate 1–2 replies (at most 2 speakers for questions/@mentions)
                   → character-to-character chain (up to N rounds)
```

A background cadence (idle time + decision interval + daily quota + quiet hours) controls how often
characters speak up on their own.

---

## Mini apps (server-hosted)

Six built-in life apps: weather, ledger, todo, anniversaries, radio, balance.

They are all **server-hosted HTML pages**; the app only provides a WebView container.
Adding or changing a mini app **does not require an app release** — restart the backend and it is live.

### Layout

```
backend/miniapps/
├── manifest.json            Manifest: id / name / icon / color / description
├── common/sdk.js            Shared SDK: scoped-ticket header auth + API wrapper
├── common/style.css         Shared styles
├── weather/index.html       Weather (two cities, rain alerts)
├── ledger/index.html        Ledger (quick entries, monthly summary)
├── todo/index.html          Todo list
├── anniversary/index.html   Anniversary countdown
├── radio/index.html         External radio
└── balance/index.html       Provider balances
```

On launch the app requests `GET /api/miniapps` for the manifest, then loads
`/miniapps/<id>/index.html?token=<scoped-ticket>`.

### Auth flow

```
App/Admin credential
   │  GET /api/ticket                    GET /api/ticket?scope=mini:<app>
   ▼                                              ▼
12-hour generic media ticket            12-hour app-scoped ticket
   │                                              │
   ▼                                              ▼
/media/, /uploads/ only                 /miniapps/<app>/index.html?token=ticket
                                                  │
                                                  ▼
                                     sdk.js strips token from the URL (replaceState)
                                     and sends it via X-App-Token header only
                                                  │
                                                  ▼
                         mini:<app> ticket: only that app's KV/events + read-only chars/weather
                         balance scope: only GET /api/mini/balance
```

- Tickets expire after **12 hours**; the app renews them automatically;
- A **generic** media ticket only reaches `/media/` and `/uploads/` — it cannot call `/api/mini/*`,
  `/api/bootstrap`, chat endpoints, or the admin API;
- Each mini app receives a **`mini:<app>` scoped ticket** (for example `mini:todo`); the backend
  verifies that the requested `app` matches the ticket scope, so one app's ticket cannot read or
  write another app's KV/events (`403`);
- The balance mini app uses a separate `scope=balance` ticket accepted only by
  `GET /api/mini/balance`;
- Tickets are HMAC-SHA256 signed; the ticket key is generated randomly on first start and stored in
  `data/ticket_secret` with mode `600` (never in source, survives restarts). Rotating the key
  invalidates all issued tickets.

### Available endpoints

| Endpoint | Method | Access / limits |
|---|---|---|
| `/api/mini/chars` | GET | App/admin token or a scoped mini ticket; returns only character `id` + name |
| `/api/mini/kv` | GET / POST | App/admin token or the matching `mini:<app>` ticket (generic media tickets are rejected). Only allow-listed `(app, key)` pairs; per value ≤ 200 KB, nesting depth ≤ 10, per-app ≤ 64 rows, global ≤ 1000 rows and ≤ 2,000,000 chars; oversized/quota writes fail loudly (400/429), never silently truncate |
| `/api/mini/events` | GET / POST | GET: App/admin token only (tickets are rejected). POST: App/admin token or matching `mini:<app>` ticket; allow-listed apps, content ≤ 200 chars; identical `app + content` is deduplicated within 90 s regardless of `cid`; hard cap 5000 rows with oldest rolling out, plus 7-day cleanup |
| `/api/mini/weather` | GET | App/admin token or scoped mini ticket |
| `/api/mini/balance` | GET | `scope=balance` ticket or App/admin token only; 60 s cache, 10 s anti-spam for forced refresh |

### Build your own mini app

1. Create `backend/miniapps/<id>/index.html` and include `../common/sdk.js`;
2. Add an entry to the `apps` array in `manifest.json` (id / name / icon / color / description);
3. If the new app needs KV/events, register its `<id>` and allow-listed `(app, key)` pairs in
   `_MINI_KV_ALLOWED`, `_MINI_KV_SHAPES` and `_TICKET_MINI_APPS` in `backend/main.py`; the allow-list
   is deliberate, not an arbitrary key-value space;
4. Use `MINI.kvGet / kvSet / event / weather / api` from the page;
5. Restart the backend — no app release is needed; the WebView requests a `mini:<id>` ticket automatically.

Minimal example using a built-in allow-listed pair:

```html
<script src="../common/sdk.js"></script>
<script>
  MINI.kvGet('todo', 'items').then(function (r) {
    document.body.textContent = 'Items: ' + ((r.value || []).length);
  });
</script>
```

### Security boundaries

- The WebView only allows same-origin HTTPS navigation (`localhost` / emulator addresses are allowed
  for local debugging); `javascript:`, `file:`, `data:`, and external domains are blocked;
- Pages never receive the app's long-lived token or the admin token; each page gets only its own
  scoped 12h ticket, and server-side handlers re-check that the ticket scope matches the requested app;
- `chars` returns only ids and names — never personas, memories, or chat content;
- Mini-app pages escape text, use `data-idx` indices with delegated events instead of interpolating
  data into inline JS handlers, strip the token from the address bar after load, and are protected by
  `X-Frame-Options: SAMEORIGIN` + CSP `frame-ancestors 'self'`.

---

## AI location (fold world)

- Each character lives on a 14-node point-and-line map (`backend/world_graph.py`). Position is a continuous coordinate (1 unit ≈ 1 minute of walking) stored in `char_position`; it survives restarts.
- **Backend-only state**: the position is never shown in the UI. `ai._world_context_text()` injects the character's location into the chat prompt (idle: tells the character their current location, e.g. at home; moving: route + elapsed + ETA; reroutes are mentioned explicitly).
- **Plans**: after the last message, an idle gap of `travel_idle_secs` (default 300s) triggers one LLM decision; without new messages it re-decides every `travel_rejudge_secs` (default 1800s). No judging while moving or while a plan is pending; at most 2 concurrent decisions (`world_graph._judge_sem`).
- **Movement**: the judge returns `{go, to, after_min, reason}`. At the planned time (or immediately) the shorter of “straight shortcut” and “walk the graph” is used; a new plan while moving reroutes from the current point; arrival is recorded in `position_logs`.
- **Failure-safe**: timeout / invalid JSON / unknown destination → up to 3 retries, then stay put. Chinese place names are accepted; the Chinese names for home and the legacy apartment name both map to `apartment`.
- **Judge model**: any OpenAI-compatible `/chat/completions`; defaults to opencode zen go `deepseek-v4.1-flash`. Env: `WORLD_GRAPH_KEY`, `WORLD_GRAPH_BASE` (default `https://opencode.ai/zen/go/v1`), `WORLD_GRAPH_MODEL` (`OPENCODE_GO_*` also accepted).
- **Admin APIs** (require `X-Admin-Token`): `GET /api/position?cid=`, `GET /api/position/logs?cid=&limit=`, `POST /api/position/plan`, `POST /api/position/judge`.
- Regression tests: `backend/test_world_graph.py` (offline).

---

## Security & data protection

**Data security is a first-class design goal of this project.** Stories stores private chats,
long-term memories, daily mini-app data (ledger, todo, anniversaries, location), media, and model
API settings on infrastructure you control. The defaults are therefore **fail-closed** and minimize
credential exposure.

### Administrator login is fail-closed — administrators are locked out too

- Failed admin logins are limited by **5 failures per source IP** or **20 failures globally**: reaching either limit locks admin login for **60 s**; failure counters reset after 5 minutes without failed attempts.
- Once either lock is active, **every login attempt is rejected before the password is checked —
  including a correct admin password and including the administrator account** — until the 60 s lock expires.
  There is no administrator bypass.
- **This is deliberate, for data safety.** It prevents an attacker who triggered the lock from continuing
  to submit password guesses, and prefers temporarily denying admin login over risking exposure of chats,
  memories, character data, model settings, and API keys. The accepted trade-off is a temporary 60 s
  login availability window after abuse; wait for the lock to expire and avoid wrong attempts.
- Already-issued, unexpired admin tokens remain valid until their **12-hour** TTL, so an active admin
  session is not interrupted.
- Always deploy behind nginx as shown below, replace `X-Forwarded-For` with `$remote_addr`, and never
  expose port `8001` publicly. Lock state is in-process (this project runs a single uvicorn process).
- Admin tokens are HMAC-SHA256 signed, valid for **12 hours**, kept in `sessionStorage` (not
  `localStorage`, cleared when the tab closes), never placed in URLs or query strings; media URLs use
  12-hour tickets from `/api/ticket`.
- `/admin/api/*` endpoints require the `X-Admin-Token` header; unauthenticated requests receive `401`
  **before** request validation, so anonymous callers cannot probe parameter schemas.

### Other security defaults

- **Scoped tickets**: generic 12 h media tickets only access `/media/` and `/uploads/`; each mini app
  gets a `mini:<app>` ticket limited to its own allow-listed KV/events and read-only `chars/weather`;
  balance uses `scope=balance`. Normal `/api/*` endpoints accept only request headers, never query tokens;
  `/api/mini/*` also accepts a scoped mini ticket via query for legacy links/SDK compatibility (the
  bundled SDK moves it into a header), and media/uploads accept query tokens for direct URLs
  (legacy query `APP_TOKEN` remains accepted only for media/old client compatibility).
- **Upload protection**: images are validated by magic bytes **and file structure** (PNG chunk/CRC,
  JPEG SOF/SOS/EOI, GIF/WEBP/BMP/HEIC); audio/video uploads validate container headers; uploads are
  streamed with hard size limits; user voice uploads have an independent quota (12/min, 300/day per
  character) and temporary files are deleted when no message references them; non-inline media is
  forced to `Content-Disposition: attachment` + `application/octet-stream`.
- **Request limits**: body-size middleware before parsing (`/admin/login` 16 KB, `/api/mini/*` 512 KB,
  JSON 2 MB, multipart 105 MB), password length ≤ 1024, KV nesting depth ≤ 10 and row/byte quotas,
  duplicate-safe event window and 5000-row event cap.
- **Security headers**: CSP (`frame-ancestors 'self'`, `connect-src 'self'`, etc.),
  `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy`, and `Cache-Control: no-store` on admin pages;
  nginx uses `server_tokens off`; the nginx example below also sends HSTS and applies per-IP `limit_req` rate limits.
- **SSRF guard (`backend/netguard.py`)**: only `http/https`, only global public IPs (blocks loopback,
  private, CGNAT, link-local, IPv4-mapped private, reserved/multicast), redirects revalidated at every
  hop, TCP connection pinned to the validated IP (SNI/certificate validation still uses the original
  hostname), proxy environment variables disabled, and response byte caps on all fetched media.
- **Secrets and keys**: API keys come only from environment variables or local secret JSON files
  (keep them `chmod 600`); the Anysearch key and cloud AK/SK are never echoed to the browser or stored
  in SQLite (`search_api_key`, `volc_ak/sk`, `aliyun_ak/sk` are masked in the admin API and stripped
  on write). Logs redact common secret patterns. `secrets.env`, token secrets, and `data/` are excluded
  from git and Docker images.
- **Runtime isolation**: the Docker image runs as non-root **UID/GID 10001**, contains no tests or probe
  files, uses a pinned base-image digest, and keeps all persistent data on an explicit data volume.
  See [Development & tests](#development--tests) and `backend/test_security*.py` for regression coverage.

---

## Deployment

### 0. Prerequisites

- A Linux server (**1 core / 1.5 GB RAM / 5 GB disk is enough**)
- Docker 20.10+
- A domain name (optional; IP + self-signed cert works for testing)

### 1. Clone

```bash
git clone https://github.com/klwy9768/stories.git
cd stories
```

### 2. Environment file

Create `secrets.env` (**never commit it**):

```ini
# Generate STORIES_APP_TOKEN with: openssl rand -hex 16
STORIES_APP_TOKEN=<generated token>
# If unset, a random password is generated at startup and printed to the log
ADMIN_PASSWORD=<strong admin password>
DEEPSEEK_API_KEY=<your key>
# Optional: multiple keys separated by commas (DEEPSEEK_API_KEYS=key1,key2)
ARK_API_KEY=<your key>
DASHSCOPE_API_KEY=<your key>
MINIMAX_API_KEY=<your key>
MINIMAX_GROUP_ID=<your group id>
# Optional: set explicitly; otherwise generated with 0600 in the data directory.
# Rotating these invalidates all admin tokens / tickets.
# ADMIN_TOKEN_SECRET=<generated secret>
# STORIES_TICKET_SECRET=<generated secret>
# Optional search key: read only from env/secret files, never echoed to the browser or stored in SQLite
# ANYSEARCH_API_KEY=<your key>
# Optional: AI location (fold world) judge model; default opencode zen go deepseek-v4.1-flash
# WORLD_GRAPH_KEY=<your key>
# WORLD_GRAPH_BASE=https://opencode.ai/zen/go/v1
# WORLD_GRAPH_MODEL=deepseek-v4.1-flash
```

Generate tokens and protect the file:

```bash
openssl rand -hex 16   # use as STORIES_APP_TOKEN
openssl rand -hex 32   # use as ADMIN_TOKEN_SECRET / STORIES_TICKET_SECRET
chmod 600 secrets.env
```

> `secrets.env` is passed with `--env-file`; it is never baked into the image. Keep it root-owned
> with mode `600` and outside the data volume (or otherwise restricted to the operator).
>
> The image trusts `X-Forwarded-*` from the nginx reverse proxy (`--forwarded-allow-ips=*`) so
> Docker port publishing does not break client IP detection or redirect schemes. Keep `-p
> 127.0.0.1:8001:8001` (or an internal compose network) and let nginx overwrite `X-Forwarded-For`;
> never expose port `8001` directly.

### 3. Build and run

The image runs as non-root **UID/GID 10001 (`stories`)**. Create the data directory and give that
UID ownership before the first start (and after upgrading from an older root-run image):

```bash
sudo mkdir -p /srv/stories/data
sudo chown -R 10001:10001 /srv/stories/data
```

Build and start:

```bash
# The Dockerfile pins a base-image digest, installs pinned Python versions, and installs
# imageio-ffmpeg (a static ffmpeg binary) to transcode app voice recordings to WAV for DeepSeek ASR.
# Default pip index is official PyPI; build-arg lets you override it for a mirror:
docker build -t stories-server .
# docker build --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple -t stories-server .

docker run -d --name stories-server \
  --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 \
  -v /srv/stories/data:/app/data \
  --env-file ./secrets.env \
  stories-server
```

All data lives in `/srv/stories/data`; deleting the container does not lose anything. If the host
directory is not writable by UID 10001, the container will fail or be unable to write the database
and secrets — keep the ownership above.

Health check (every `/api/*` endpoint requires the App token):

```bash
curl -s -H "X-App-Token: <your-app-token>" http://127.0.0.1:8001/api/app_version
```

### 4. Reverse proxy and HTTPS

nginx example (replace `example.com`):

```nginx
# Per-IP rate limit for the API (excess requests receive 429).
limit_req_zone $binary_remote_addr zone=stories_api:10m rate=10r/s;

server {
    listen 443 ssl http2;
    server_name example.com;
    server_tokens off;

    ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    limit_req_status 429;

    # Default body limit; upload routes below raise it only where required.
    client_max_body_size 2m;
    client_body_timeout 30s;

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        # Overwrite any client-supplied XFF with the real peer address (never append it)
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;   # long polling needs a longer read timeout
    }

    location ^~ /api/mini/ {
        client_max_body_size 512k;
        limit_req zone=stories_api burst=30 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # API: 2 MB default body limit + per-IP rate limit
    location /api/ {
        client_max_body_size 2m;
        limit_req zone=stories_api burst=30 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # Large upload routes: allow deeper bodies only on the specific endpoints
    location ~ ^/api/(favorites/upload|music/upload|moments/post)$ {
        client_max_body_size 105m;
        limit_req zone=stories_api burst=10 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    location ~ ^/api/(chat/send_video|group/send_video)$ {
        client_max_body_size 55m;
        limit_req zone=stories_api burst=10 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    location ~ ^/api/(character/avatar|chat/send_image|chat/voice|group/send_image|kb/upload)$ {
        client_max_body_size 12m;
        limit_req zone=stories_api burst=20 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # extra Basic auth layer for the admin console
    location /admin {
        auth_basic "admin";
        auth_basic_user_file /etc/nginx/.htpasswd;
        client_max_body_size 15m;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location = /admin/login {
        auth_basic "admin";
        auth_basic_user_file /etc/nginx/.htpasswd;
        client_max_body_size 16k;
        client_body_timeout 15s;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
The example enables **HSTS**, per-IP **`limit_req`** rate limiting (`429` on excess), and a **2 MB default
body limit for `/api/`** with larger limits only on the upload routes. The `Dockerfile` starts uvicorn
with `--forwarded-allow-ips=*` so `X-Forwarded-*` from nginx works through Docker port publishing; keep
port `8001` bound to `127.0.0.1` (or an internal compose network), overwrite `X-Forwarded-For` with
`$remote_addr`, and never expose port `8001` publicly — otherwise admin login per-IP rate limiting and
the `/admin` redirect scheme will be wrong.

Issue a certificate:

```bash
sudo certbot --nginx -d example.com
```

> The public client **only trusts system CAs**, so use a real certificate (Let's Encrypt is fine).
> If you insist on a self-signed certificate, you must restore the client's trust logic yourself.

### 5. Build the client

```bash
cd app
# Token/API base come from --dart-define; no secret is stored in tracked files.
flutter pub get
flutter build apk --release \
  --dart-define=API_BASE=https://example.com \
  --dart-define=STORIES_APP_TOKEN=<your-app-token>
```

Output: `build/app/outputs/flutter-apk/app-release.apk`. The token inside an APK can be extracted — only install it on trusted devices and never share APKs carrying a token.

For in-app updates, place the APK at `<data>/uploads/Stories.apk` (served as `/uploads/Stories.apk`) and
write `<data>/app_version.json` so `GET /api/app_version` advertises it:

```json
{"version": "1.0.1", "notes": "Release notes shown in the update dialog", "apk": "/uploads/Stories.apk", "sha256": "<apk sha256>", "size": 12345678}
```

The client compares `version` with its built-in version, downloads `apk`, and verifies `size` plus
`sha256` (or `md5`) before installing; if both hashes are missing it refuses to install.

### 6. Upgrade and rollback

```bash
# The data volume stays owned by UID 10001 across upgrades
sudo chown -R 10001:10001 /srv/stories/data

# upgrade
git pull
docker build -t stories-server:new .
docker stop stories-server && docker rm stories-server
docker run -d --name stories-server --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 -v /srv/stories/data:/app/data \
  --env-file ./secrets.env stories-server:new

# rollback: switch back to the old tag (stop/remove the current container first)
docker stop stories-server && docker rm stories-server
docker run -d --name stories-server --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 -v /srv/stories/data:/app/data \
  --env-file ./secrets.env stories-server:old
```

Schema migrations run automatically at startup and are additive (new columns/tables), so existing data stays intact.

---

## Disaster recovery & backup

### Data safety baseline

| Measure | Details |
|---|---|
| SQLite WAL | `journal_mode=WAL` + `busy_timeout=5000` + `synchronous=NORMAL`; the log replays after a crash |
| Single volume | Database, media, vectors, and uploads all live on the mounted volume; the container can be rebuilt anytime |
| Non-root runtime | Image runs as UID/GID `10001`; `/srv/stories/data` must be owned by `10001:10001` |
| Fail-fast startup | The service refuses to start without `STORIES_APP_TOKEN` — it never runs unauthenticated |
| Fail-closed admin lock | 5 failures from one IP or 20 globally trigger a 60 s login lock (counters reset after 5 min without failures); the lock rejects **everyone, including administrators with the correct password**; deliberate data-security choice |
| Scoped credentials | Media tickets (12h) reach only `/media/` and `/uploads/`; each mini app needs its own `mini:<app>` ticket; admin tokens live 12h in `sessionStorage` and never enter URLs |
| Secrets at rest | `secrets.env` is `--env-file` only; token secrets are generated with mode `600`; `ANYSEARCH_API_KEY` and cloud AK/SK are read only from env/secret files and never echoed/persisted to SQLite |
| Schema migrations | `ALTER TABLE` / table creation on startup; old databases upgrade in place |
| Ticket / admin keys | Generated and persisted automatically (`data/ticket_secret`, `data/admin_token_secret`, mode `600`); survive restarts and never appear in source; rotating invalidates old tickets/tokens |

### Backup strategy (reference)

| Frequency | Content | Retention |
|---|---|---|
| Daily 03:00 | `stories.db` + config snapshot | 30 days |
| Sunday 04:00 | Full (database + media + vectors + uploads) | 90 days |
| 1st of month, 04:30 | Full archive | Forever |

- Backups go to a **private** object-storage bucket with versioning enabled; only recent copies stay on the server;
- Lifecycle rules expire old backups automatically so storage costs do not creep;
- Media directories are **incrementally synced** (about every 5 minutes), cutting RPO from a day to minutes;
- Times and retention are examples — tune them to your data size.

### Restore drills

A backup you never restore is not a backup. Do this quarterly:

1. Download the latest full backup to a temporary directory;
2. Start a throwaway container on another port with that directory as the data volume;
3. Check: character count, the last 20 messages, media accessibility, mini-app KV reads, memory retrieval;
4. Destroy the temporary container once verified.

### Degradation under upstream failures

| Scenario | Behavior |
|---|---|
| Primary model key exhausted / rate-limited | Multi-key rotation with cooldown, automatic fallback to a backup model |
| Embedding / rerank service down | Memory retrieval falls back to keyword matching; replies are not blocked |
| TTS upstream failure | Content-hash cache is reused when possible; otherwise this message is text-only |
| DeepSeek ASR unavailable / unsupported audio | ffmpeg normalizes locally; ASR failure or audio over 10 minutes falls back to the multimodal transcription model chain |
| News fetch failure | News is skipped; chat is unaffected |
| Object storage unavailable | Backup jobs fail, but the app keeps running (local volume is writable); monitor job exit codes yourself |

### Upgrade & rollback

- Keep images by version; rollback means switching the image tag and restarting;
- Migrations are mostly **additive** (new columns/tables), so old code can still read the new database;
- Pause writes (stop the container) before a rollback to avoid half-written state.

---

## Configuration

Secret loading priority (highest to lowest): **environment variables > `<data>/secrets.json` > `backend/secrets.local.json` > `~/.stories_secrets.json`**.
Among the JSON files, `<data>/secrets.json` overrides `backend/secrets.local.json`, which overrides `~/.stories_secrets.json`; environment variables always win.

| Variable | Description |
|---|---|
| `STORIES_APP_TOKEN` | App access token (**required**; the service refuses to start without it unless `STORIES_ALLOW_NO_AUTH=1` is explicitly set for local debugging) |
| `ADMIN_PASSWORD` | Admin console password. If unset, a random password is generated at startup and printed to the log (set it explicitly in production) |
| `ADMIN_TOKEN_SECRET` | Optional HMAC key for admin tokens; if unset, auto-generated as `data/admin_token_secret` with mode `600`. Changing it invalidates all admin tokens |
| `STORIES_TICKET_SECRET` | Optional HMAC key for URL tickets; if unset, auto-generated as `data/ticket_secret` with mode `600`. Changing it invalidates all tickets |
| `ANYSEARCH_API_KEY` | Optional Anysearch key; read only from env/secret files, never written to SQLite or echoed to the browser |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_API_KEYS` / `DEEPSEEK_BASES` / `DEEPSEEK_KEY_PIN` | DeepSeek official API keys (single key or comma-separated list) and optional bases / per-character key pinning. Voice transcription only uses official `deepseek.com` bases (`/v1/tools/asr`); relay/custom bases are skipped and fall back to multimodal transcription |
| `ARK_API_KEY` / `ARK_API_KEYS` | Volcengine Ark (Doubao) key(s) |
| `DASHSCOPE_API_KEY` / `DASHSCOPE_HOST` | DashScope embeddings, rerank, and the SystemOne lightweight decision fallback |
| `MINIMAX_API_KEY` / `MINIMAX_GROUP_ID` | MiniMax TTS and video generation |
| `XAI_API_KEY` / `XAI_PROXY` | Optional xAI models (requires a SOCKS5 proxy) |
| `VOLC_AK` / `VOLC_SK`, `ALIYUN_AK` / `ALIYUN_SK` | Optional balance-query credentials; read only from env/secret files, masked in admin API |
| `WORLD_GRAPH_KEY` / `WORLD_GRAPH_BASE` / `WORLD_GRAPH_MODEL` | Optional AI location judge model (`OPENCODE_GO_KEY` / `OPENCODE_GO_BASE` / `OPENCODE_GO_MODEL` also accepted) |
| `STORIES_DATA_DIR` | Data directory (default `/app/data` in the image) |
| `STORIES_DB_PATH` | Optional override for the SQLite database path (default `<STORIES_DATA_DIR>/stories.db`) |
| `STORIES_CORS_ORIGINS` | Optional comma-separated allowed origins; empty means CORS middleware is not installed |
| `STORIES_ALLOW_NO_AUTH` | Local debugging only; explicit `1` disables App token checks. Never set in production |
| `STORIES_MAIL_CONF` | Optional path to the mail notification config file (see below) |
| `STORIES_FFMPEG` | Optional ffmpeg binary path override for voice transcription; the image already provides `/usr/local/bin/ffmpeg` |

---

## Email notifications (optional)

Sends backup results or scheduled-task failures to an inbox. **Disabled by default.**

1. Copy the template into your data directory:

```bash
cp backend/mail_self.conf.example /path/to/data/mail_self.conf
```

2. Fill in `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` (app-specific password)
   and `TO` (recipients).
3. Send:

```bash
cd backend
python mailer.py "Backup failed" "Job exited with code 1 on 2026-11-02"
```

If `SMTP_PASS` or `TO` is empty the feature is disabled and no connection is attempted.
The config file contains a password and is listed in `.gitignore` — never commit it; set
`chmod 600` on it. `STORIES_MAIL_CONF` can point to a different path, and `SMTP_*` / `TO`
environment variables override file values.

Or call it from code:

```python
import mailer
mailer.send("Subject", "Body")
```

---

## Development & tests

```bash
cd backend
python test_smoke.py          # smoke tests
python test_security.py       # token / ticket / upload / mini-app KV regressions
python test_security_vulns.py # Host / login-lock / header regressions
python test_security_hardening.py # scoped tickets, voice, deep JSON, image structure, SSRF...
python test_memory.py         # memory system
python test_memory_regressions.py # memory/KB regression cases
python test_media.py          # media + local ffmpeg/ASR transcode test (offline; RUN_MEDIA_API=1 for live APIs)
python test_logging.py        # logging (including secret redaction)
python test_mailer.py         # email notification (offline)
python test_admin.py          # admin API
python test_full_chain.py     # end-to-end flows
python test_world_graph.py    # AI location graph/movement
python test_audit_fixes.py    # data/media/memory/HTTP connection-pool audit regressions (offline)
python test_voice_image.py    # voice pipeline (offline by default; RUN_LIVE_AI=1 for live vision calls)

# Flutter client tests (from the repository root)
cd ../app
flutter test
flutter test --dart-define=API_BASE=https://example.com
```

Backend dependencies are single-sourced in `backend/requirements.txt` (runtime + test client `httpx` +
`imageio-ffmpeg`); `backend/requirements-dev.txt` references it for development tooling, and the
`Dockerfile` installs `requirements.txt` directly so CI, Dependabot, and production never drift.

CI runs fourteen offline backend scripts (`test_smoke.py`, `test_security.py`, `test_security_vulns.py`,
`test_security_hardening.py`, `test_memory.py`, `test_memory_regressions.py`, `test_world_graph.py`,
`test_media.py`, `test_logging.py`, `test_mailer.py`, `test_admin.py`, `test_full_chain.py`,
`test_audit_fixes.py`, and `test_voice_image.py`), builds the Docker image and verifies non-root user,
`ffmpeg` symlink, real m4a → WAV transcode inside it, and the `/admin` redirect scheme through a
published container port with `X-Forwarded-Proto: https`, plus a Flutter client job
(`flutter pub get`, `flutter analyze`, `flutter test` with and without `API_BASE`). Tests use temporary
data directories and never touch production data.
`test_media.py` is offline by default; set `RUN_MEDIA_API=1` to hit the real image/TTS APIs.
It covers speech-transcription chunking, DeepSeek `/v1/tools/asr` multipart requests, error/key
failover, non-official base skipping, and fallback to the legacy multimodal transcription chain.
`test_security_hardening.py` covers the fail-closed admin lock (including the administrator being
rejected during a lock), scoped mini-app tickets, upload structure validation, voice lifecycle and
deep-JSON handling.
Client tests cover URL/ticket helpers, API request/response handling, local profile/scores, license
page rendering, and the games hub.

---

## Open-source components & credits

This project stands on the following open-source work. The in-app "Settings → Open-source licenses"
page lists the main runtime components.

### Client (Flutter / Dart)

| Component | License | Purpose |
|---|---|---|
| [Flutter](https://github.com/flutter/flutter) / Dart | BSD-3-Clause | Cross-platform framework and runtime |
| [wechat_assets_picker](https://github.com/fluttercandies/flutter_wechat_assets_picker) | Apache-2.0 | WeChat-style gallery picker |
| [wechat_camera_picker](https://github.com/fluttercandies/flutter_wechat_camera_picker) | Apache-2.0 | WeChat-style camera |
| [photo_manager](https://github.com/fluttercandies/flutter_photo_manager) | Apache-2.0 | Gallery access |
| [video_player](https://github.com/flutter/packages) | BSD-3-Clause | Video playback |
| [audioplayers](https://github.com/bluefireteam/audioplayers) | MIT | Voice message playback |
| [record](https://github.com/llfbandit/record) | BSD-3-Clause | Audio recording |
| [flutter_local_notifications](https://github.com/MaikuB/flutter_local_notifications) | BSD-3-Clause | Local notifications |
| [flutter_background_service](https://github.com/ekasetiawans/flutter_background_service) | MIT | Background keep-alive (long polling) |
| [webview_flutter](https://github.com/flutter/packages) | BSD-3-Clause | Mini-app WebView container |
| [shared_preferences](https://github.com/flutter/packages) | BSD-3-Clause | Local key-value storage |
| [path_provider](https://github.com/flutter/packages) | BSD-3-Clause | App sandbox directories |
| [path](https://github.com/dart-lang/core/tree/main/pkgs/path) | BSD-3-Clause | Path handling |
| [http](https://github.com/dart-lang/http) | BSD-3-Clause | HTTP client |
| [crypto](https://github.com/dart-lang/core/tree/main/pkgs/crypto) | BSD-3-Clause | Hashing (file checksums) |
| [convert](https://github.com/dart-lang/core/tree/main/pkgs/convert) | BSD-3-Clause | Encoders/decoders |
| [image_picker](https://github.com/flutter/packages) | Apache-2.0 | System camera/gallery (fallback) |
| [file_picker](https://github.com/vicajilau/flutter_file_picker) | MIT | File picking |
| [open_filex](https://github.com/javaherisaber/open_file) | MIT | Open downloaded APKs/files |
| [qr_flutter](https://github.com/theyakka/qr.flutter) / [qr](https://github.com/kevmoo/qr.dart) | BSD-3-Clause / Apache-2.0 | QR codes |
| [cupertino_icons](https://github.com/flutter/packages/tree/main/third_party/packages/cupertino_icons) | MIT | iOS-style icons |
| [flutter_launcher_icons](https://github.com/fluttercommunity/flutter_launcher_icons) (dev) | MIT | Launcher icon generation |
| [flutter_lints](https://github.com/flutter/packages) (dev) | BSD-3-Clause | Lint rules |
| Material Icons | Apache-2.0 | Icon font |

**Vendored plugin**:

| Component | License | Notes |
|---|---|---|
| `flutter_background_service_android` 6.3.1 | MIT © 2022 Eka Setiawan Saputra | Lives in `app/plugins/`; patched here for background keep-alive; original license in that directory's `LICENSE` |

### Server (Python)

| Component | License | Purpose |
|---|---|---|
| [FastAPI](https://github.com/fastapi/fastapi) | MIT | Web framework |
| [Uvicorn](https://github.com/Kludex/uvicorn) | BSD-3-Clause | ASGI server |
| [Starlette](https://github.com/Kludex/starlette) | BSD-3-Clause | ASGI toolkit underlying FastAPI |
| [Pydantic](https://github.com/pydantic/pydantic) | MIT | Request/response models |
| [python-multipart](https://github.com/Kludex/python-multipart) | Apache-2.0 | Form and upload parsing |
| [NumPy](https://github.com/numpy/numpy) | BSD-3-Clause | Vector storage and cosine similarity |
| [httpx](https://github.com/encode/httpx) | BSD-3-Clause | HTTP client (also used by tests) |
| [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python) | Apache-2.0 | Simplified/Traditional Chinese conversion (Python port of OpenCC) |

The Docker image also installs [`imageio-ffmpeg`](https://github.com/imageio/imageio-ffmpeg)
(BSD-2-Clause, a Python wrapper that bundles a static FFmpeg binary) for voice transcription/transcoding;
FFmpeg itself is LGPL/GPL depending on the enabled codecs in that build.

### Third-party services (not open source)

The **code and models of these services are not in this repository**; they are called over APIs.
Using them means accepting their terms and paying their fees.

| Service | Purpose |
|---|---|
| DeepSeek platform | Main chat models, web search API, speech recognition (`/v1/tools/asr`) |
| Volcengine Ark (Doubao) | Main chat, judging, vision, multimodal transcription fallback |
| Alibaba Cloud DashScope | Text embeddings, rerank, SystemOne decision fallback |
| MiniMax | TTS, video generation |
| anysearch (optional) | Fallback web-search channel |
| OpenCode Zen Go (optional; default AI-location judge) | AI-location travel decision model (`WORLD_GRAPH_*`) |
| Open-Meteo (free, no key required) | Weather mini-app geocoding and forecast |
| Alibaba Cloud SMS / billing APIs (optional) | Mini-app balance queries |

### Design references

The **implementation ideas** for refusal scrubbing, reply segmentation, proactive messages, web-search
injection, and memory retrieval draw on public prompt-engineering practice and the author's earlier
private versions. All code in this repository is a reimplementation; no code or assets from those
sources are included.

The built-in mini games are original implementations as well; their gameplay corresponds to classic
games: 2048 (original by Gabriele Cirulli, MIT), "Jump", match-3, and a vertical shooter. None of their
code, images, or audio is used.

---

## Known limitations

- Single machine, single process — no horizontal scaling (SQLite + in-process queue)
- The admin console uses one shared password, not multi-user accounts. Login is **fail-closed**: after
  5 failed attempts from one IP or 20 globally, admin login is locked for 60 s (failure counters reset
  after 5 minutes without failures), so even the administrator with the correct password is locked out
  until the lock expires — chosen for data security (see
  [Security & data protection](#security--data-protection))
- No built-in TLS — put nginx/Caddy in front
- Model providers require your own keys, and you pay for usage
- No production character personas are bundled (only three fictional sample chats for the offline `DEMO=true` preview); create your own

---

## Commercial and multi-user use (important)

This project is released under the **MIT license**, which permits commercial use, modification,
and redistribution. However:

**The current architecture is not suitable for direct multi-user commercial deployment (SaaS).**

| Limitation | Details |
|---|---|
| Single machine, single process | SQLite + in-process queue; no horizontal scaling, and multiple instances would contend for the same database file |
| No tenant isolation | All characters, messages, and memories live in one dataset; there is no "user" concept, so data cannot be isolated per tenant |
| Single admin password | The admin console uses one shared password, not an account system |
| No billing or quotas | No billing, subscriptions, invoices, or per-user quotas/rate limits; the operator pays for all model usage |
| No audit or compliance tooling | No operation audit log, retention policy, or real-name verification |

For a multi-user commercial product you would need to replace the database (PostgreSQL/MySQL),
add a real message queue, implement tenant isolation and authentication, add billing and rate limiting,
and build audit/compliance features. That is a substantial rewrite — **do not ship this version to
external users as-is**.

Single-user use, family or small-team internal use, and prototyping are all fine.

---

## Content policy

This repository provides a **framework** only; it ships no character prompts, personas, or corpora.

| Item | Default state | Notes |
|---|---|---|
| Reminder plugin | **Prompts and keywords are empty; the feature is disabled** | Fill in the judge prompt, reminder prompt, and keywords under "Settings → Reminder"; if any is empty, nothing is injected into the model |
| Character personas, knowledge base, corpora | **Empty** | Created and imported by the operator |
| Demo mode (`--dart-define=DEMO=true`) | 3 short fictional sample chats in `app/lib/demo_data.dart` | Offline UI preview only — no backend connection and no real user data |
| Built-in mini games / mini apps | Neutral | Ledger, todo, anniversaries, radio, weather, balance |

**Why empty by default**: prompts are business content and vary widely between use cases, so they are
better left to each operator — and each operator is responsible for what they configure.

**All built-in prompts have been compliance-reviewed**: the system prompts, memory extraction,
segmentation, and group-chat templates in this repository have been neutralized and reviewed for
compliance, and contain no unlawful or explicit content. You may modify the prompts for your own use,
but **you must ensure that your modified content complies with local laws and the terms of the model
services you use**. All consequences arising from modification or use are borne by the user.

**Operator responsibilities**:

- Ensure configured character content and generated content comply with local law;
- Ensure compliance with the terms of the model services you call (DeepSeek / Volcengine Ark / DashScope / MiniMax, etc.);
- If you offer the service to others, handle content moderation, real-name verification, and filings as required.

The author is not responsible for content configured by operators or its consequences.

## Disclaimer

This project is for technical learning and personal use. All built-in prompts have been
compliance-reviewed; operators bear full responsibility for any modifications to those prompts and
for the content and consequences arising from them. Operators must ensure their configured
character content, generated content, and usage comply with local law and the terms of the model
services they call. The author is not responsible for operators' content or actions.

## License

[MIT](LICENSE)

Copyright (c) 2026 刘晨宇 · https://github.com/klwy9768/stories

> MIT permits commercial use, but the current architecture is not suitable for multi-user commercial
> deployment — see [Commercial and multi-user use](#commercial-and-multi-user-use-important).
