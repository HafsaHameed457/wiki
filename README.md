# WikiPulse

A live AI dashboard for Wikipedia: watches the Wikimedia recent-change stream,
shows what is trending right now, and uses AI to summarise the pulse and flag
edits that look like vandalism.

Built as a take-home assessment (~6 hours). All required items are complete,
and all optional extras are included: Docker/docker-compose, a Go ingestion
service, an end-to-end UI test, and a deployed live demo.

## Live demo

- **Dashboard (frontend):** https://wiki-1-iby5.onrender.com
- **Backend API:** https://wiki-xaer.onrender.com
  (health: https://wiki-xaer.onrender.com/health)
- **Source (public repo):** https://github.com/HafsaHameed457/wiki

## Architecture

- **Back end** (`backend/`): FastAPI. Connects to the Wikimedia recent-change
  Server-Sent Events stream (`https://stream.wikimedia.org/v2/stream/recentchange`),
  keeps rolling statistics (edits/minute, top-10 pages in the last 5 minutes,
  per-wiki counts), and pushes edits to browsers in real time over WebSocket
  (`/ws`) and Server-Sent Events (`/events`).
- **AI features** (`backend/app/ai.py`): pulse summary (plain English) and
  vandalism flagging. Calls an LLM only when `ANTHROPIC_API_KEY` or
  `OPENAI_API_KEY` is present in the environment; otherwise a deterministic
  heuristic is used so the feature works offline and in tests.
- **Frontend** (`frontend/`): React + TypeScript (Vite). Edits per minute,
  top-10 most-edited pages (last 5 min), wiki-filterable live feed (built from
  the starter `LiveFeed.tsx`), AI summary and vandalism flags.
- **Stream client** (`backend/app/stream.py`): built from the starter
  `stream_client.py`; replays `sample_events.jsonl` when the live stream is
  unreachable (offline/demo mode).

## Run the project

### Environment variables

Copy `.env.example` to `.env` and fill in your values (secrets are never
committed):

```
cp .env.example .env
```

| Variable | Purpose |
|----------|---------|
| `WIKIPULSE_OFFLINE` | Set to `1` to replay `sample_events.jsonl` instead of the live Wikimedia stream (offline/demo mode). |
| `GROQ_API_KEY` | Groq API key for live AI pulse summary / vandalism flagging. |
| `OPENAI_API_KEY` | OpenAI API key (alternative provider). |
| `ANTHROPIC_API_KEY` | Anthropic API key (alternative provider). |
| `GROQ_MODEL` | Groq model to use. Default `openai/gpt-oss-120b` (a confirmed-available model). |
| `WIKIPULSE_STREAM_URL` | Go ingestion service: Wikimedia SSE stream URL. |
| `WIKIPULSE_INGEST_URL` | Go ingestion service: backend `/ingest` endpoint URL. |

Without an LLM key, WikiPulse uses a deterministic local heuristic for AI
features.

### Back end

Create a Python virtual environment (outside the repo) and install dependencies:

```
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run in offline/demo mode (replays `sample_events.jsonl`, no network needed):

```
WIKIPULSE_OFFLINE=1 uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000/docs` or the dashboard (see below).

To point at the live Wikimedia stream instead, drop `WIKIPULSE_OFFLINE=1`.
Note: the live stream may be blocked in some environments; the back end falls
back to the recording automatically.

### Frontend

```
cd frontend
npm install
npm run dev      # dev server at http://localhost:5173 (proxies to :8000)
npm run build    # type-check + production build
npm run typecheck
```

The dev server proxies `/ws`, `/events`, `/ai`, `/stats`, `/health` to the
back end on port 8000, so run the back end first.

### Tests (back end)

Runs fully offline over `sample_events.jsonl` (2,000 recorded events):

```
cd backend
source .venv/bin/activate
python -m pytest
```

### AI features

The pulse summary and vandalism flag use a local heuristic unless an LLM key
is present. Run the AI tests with mocks (no key, no network):

```
cd backend
source .venv/bin/activate
python -m pytest tests/test_ai.py
```

A single live LLM call (only when `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` is
exported into the environment) is performed at final verification, never
printed or committed. No key is present in this environment, so the live call
was not executed — see AI_LOG.md.

## Decisions and assumptions

- **FastAPI (not Django)**: lightweight, excellent WebSocket/SSE support, fast
  to stand up for this scope.
- **Rolling windows anchored to the latest event in demo mode** so the
  replayed recording looks "live" rather than stale relative to wall clock.
- **Offline fallback**: when the Wikimedia stream is unreachable (403/blocked
  in this environment) the back end replays `sample_events.jsonl` on a loop.
- **LLM key never stored in the repo**: read from `os.environ` at call time;
  heuristic fallback keeps features working without a key.
- **`sample_events.jsonl` contains 2,000 lines, one of which is malformed**;
  tests assert 2,000 recorded events and 1,999 parseable ones.
- **Go ingestion service** (`go-ingestion/`): a small Go service that reads
  the Wikimedia recent-change SSE stream and forwards events to the back end's
  `/ingest`, heavily throttled to protect a small instance; optional (not
  deployed on Render, backend offline mode suffices).
- **Deployed live demo**: backend on Render, dashboard on Render (links above).

## What I would do with more time

- Replace polling with a single shared WebSocket for stats as well as the feed.
- Persist stats to Redis for multiple back-end instances.

## AI use

See `AI_LOG.md` for how AI tools were used while building, including examples,
one AI mistake, and what I deliberately did not use AI for.
