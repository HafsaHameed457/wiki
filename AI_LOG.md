# AI_LOG.md — WikiPulse

How I used AI tools while building WikiPulse, with examples of what I asked,
what I kept, what I changed or rejected and why, plus at least one mistake the
AI made. I also note what I deliberately did not use AI for.

## Examples

### 1. WebSocket broadcast pattern (kept, then substantially changed)
**Asked:** "Draft a FastAPI endpoint that broadcasts incoming Wikimedia events to
all connected WebSocket clients."

**What the AI suggested:** A global `clients: set[WebSocket]` set and, on each
event, `asyncio.create_task(ws.send_json(event))` for every client (fire and
forget).

**What I kept:** The broadcast-to-all-clients idea and the `/ws` WebSocket
endpoint.

**What I changed/rejected:** The fire-and-forget sends did not actually deliver
messages reliably — the client connected but received nothing, and exceptions
were silently swallowed. I replaced it with one `asyncio.Queue` per WebSocket
plus a dedicated drain task that `await`s `ws.send_text`, and I awaited
`broadcast` from the pump loop. This made WebSocket and SSE delivery work.

### 2. React + TypeScript dashboard layout (kept, adapted)
**Asked:** "Suggest a React + TypeScript dashboard layout showing edits per
minute, a top-10 table, and a wiki-filterable live feed."

**What I kept:** A two-column layout (stats on the left, live feed on the
right), a big "edits per minute" number, a top-10 table, and the starter
`LiveFeed.tsx` structure (WebSocket + wiki filter input).

**What I changed/rejected:** I wrote the components myself in TypeScript with
inline styles, added WS connection status, per-edit vandalism flags from
`/ai/vandalism`, and a "Generate summary" button calling `/ai/summary`. The AI
layout was a starting point, not copied verbatim.

### 3. Timestamp normalisation for the sample recording (kept, with fixes)
**Asked:** "How do I normalise Wikimedia recent-change timestamps that might be
in seconds or milliseconds, and handle missing values?"

**What I kept:** Detect millestamps (`> 1e12`) and divide by 1000; treat missing
values as "now".

**What I changed/rejected:** The AI sketch assumed every line parsed. The sample
file contains one malformed JSON line, so I added a try/except that skips bad
lines — and the tests assert 2,000 recorded lines but 1,999 parseable events.

### 4. Rolling-window stats tests (structure kept, assertions corrected)
**Asked:** "Sketch pytest tests for a sliding-window events-per-minute and
top-pages counter."

**What I kept:** The fixture pattern (load `sample_events.jsonl`, add to
`RollingStats`, assert counts).

**What I changed/rejected:** I pinned `RollingStats.reference_time` to the
latest event timestamp so the windows are deterministic regardless of wall
clock, and I anchored demo-mode windows to the latest replayed event so the
recording looks live instead of stale.

## One time the AI was wrong

The AI suggested `asyncio.create_task(ws.send_json(event))` (fire-and-forget)
for pushing events to WebSocket clients. In practice the tasks' exceptions were
silently dropped and the browser never received edits — the client connected
(`clients: 1`) but timed out waiting for a message. I diagnosed it from the
backend logs (no `WS SEND ERROR`, yet nothing received) and fixed it by moving
to per-connection queues with drain tasks that actually `await` the send, plus
using `send_text` instead of double-encoding via `send_json(json.dumps(...))`.
Lesson: I now verify real message delivery (WebSocket and SSE) rather than
trusting that a send task was scheduled.

## What I deliberately did not use AI for

- Writing `PLAN.md`, this `README.md`, and `AI_LOG.md`.
- The branch-per-component strategy, merge sequencing, and "checks pass before
  merge" rule.
- Deciding to fall back to `sample_events.jsonl` when the live stream is
  unreachable, and the heuristic AI fallback (no LLM key).
- The final verification steps and the decision to stop and report when the LLM
  key / deploy credentials are absent.
- Choosing Playwright (via Python/Node fit) over Selenium with C# for the E2E
  test — reason: this environment has Python and Node, no .NET toolchain, and
  Playwright renders a real browser reliably.
