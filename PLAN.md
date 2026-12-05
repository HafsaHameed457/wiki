# WikiPulse — take-home assessment plan

## Scope
Brief: live dashboard watching Wikimedia recent-change SSE, with rolling stats, real-time WS/SSE push, React+TS dashboard (edits/min, top-10 pages last 5 min, wiki-filterable live feed), AI pulse-summary + vandalism flag, tests, README, AI_LOG, plus optional extras.

Priorities: required items first, then extras. ~6 hour effort budget. No force-push, no merge over failing checks, secrets out of repo.

## Branches (one per component), each merged to master only after its checks pass

1. `backend` — FastAPI app: Wikimedia recentchange SSE reader, rolling stats (edits/min, top-10 pages 5 min, per-wiki counts), WebSocket + SSE push, health endpoint, offline replay from sample_events.jsonl when live stream unreachable.
   - Checks: pytest over sample_events.jsonl (2000 events) asserting rolling stats + wiki filtering; local health + WS/SSE delivery.
2. `frontend` — Vite + React + TypeScript dashboard built from starter/LiveFeed.tsx: edits-per-minute chart, top-10 table, wiki-filterable live feed, AI summary + vandalism flags.
   - Checks: `tsc --noEmit`, `vite build`, rendered dashboard.
3. `ai` — pulse-summary + vandalism-flag using LLM key from env (never printed/committed), deterministic local fallback when key absent; unit-tested with mocks; exactly one live call at very end only if key present.
   - Checks: pytest AI tests with mocks; live call only when key is in env.
4. `tests` — pytest suite (rolling stats + wiki filtering over sample_events.jsonl) + one end-to-end UI test (Playwright, chosen over Selenium C# because it runs in this Python/Node environment and is reliable; reason noted in README).
   - Checks: pytest green; E2E test passes.
5. `docs` — README.md (run instructions, decisions, assumptions, more-time items) + AI_LOG.md (3–5 AI examples incl. one AI mistake + items not done with AI).
6. `extras` — docker-compose.yml + Dockerfiles for backend/frontend. Go ingestion service skipped: Go toolchain not available in this environment; ingestion already in Python FastAPI (noted in README).
   - Checks: `docker compose up` starts the stack.

## Constraints honored
- One branch per component; focused commits; merge to master only after checks pass.
- master pushed and in sync with origin/master; clean working tree at end.
- Secrets (LLM key, deploy creds) never committed or printed.
- If LLM key missing at final verification, deploy creds unavailable, a check can't go green, or budget exhausted: stop and report with evidence + what input is needed to resume.
