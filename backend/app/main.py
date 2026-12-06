"""WikiPulse FastAPI back end.

Serves:
  GET  /health          - health + mode + client count
  GET  /stats           - rolling stats (edits/min, top-10 pages 5min, wiki counts)
  WS   /ws              - live edits pushed to browsers
  GET  /events          - Server-Sent Events stream of edits
  POST /ingest          - accept an edit event from the Go ingestion service
  POST /ai/summary      - pulse summary over recent edits
  POST /ai/vandalism    - vandalism flag for a single edit

The Wikimedia recent-change SSE stream is read on startup and broadcast to all
connected WebSocket and SSE clients.  When the live stream is unreachable the
app falls back to replaying sample_events.jsonl (offline/demo mode).  The Go
ingestion service (go-ingestion/) can also POST edit events to /ingest.
"""

from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .ai import pulse_summary, vandalism_flag
from .stats import RollingStats
from .stream import StreamReader

app = FastAPI(title="WikiPulse")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

stats = RollingStats(
    retention_seconds=600,
    max_events=int(os.environ.get("MAX_EVENTS", "2000")),
)
offline = os.environ.get("WIKIPULSE_OFFLINE", "0") == "1"
reader = StreamReader(stats, offline=offline)


@app.on_event("startup")
async def startup() -> None:
    reader._task = asyncio.create_task(_pump())


async def _pump() -> None:
    async for event in reader.events():
        await reader.broadcast(event)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "mode": "offline" if reader.offline else "live",
        "clients": len(reader.ws_queues),
        "events": stats.total(),
    }


@app.get("/stats")
def stats_endpoint():
    return {
        "edits_per_minute": stats.edits_per_minute(),
        "top_pages": stats.top_pages(window_minutes=5, limit=10),
        "wiki_counts": stats.wiki_counts(),
        "total": stats.total(),
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    reader.add_ws(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        reader.remove_ws(websocket)


@app.get("/events")
async def events():
    q = reader.add_sse()

    async def event_generator():
        try:
            while True:
                payload = await q.get()
                yield f"data: {payload}\n\n"
        finally:
            reader.remove_sse(q)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/ai/summary")
async def ai_summary(request: Request):
    body = await request.json()
    events = body.get("events", [])
    summary = await asyncio.to_thread(pulse_summary, events)
    return {"summary": summary}


@app.post("/ai/vandalism")
async def ai_vandalism(request: Request):
    body = await request.json()
    edit = body.get("edit", {})
    return await asyncio.to_thread(vandalism_flag, edit)


@app.post("/ingest")
async def ingest(request: Request):
    """Accept a single edit event forwarded by the Go ingestion service.

    Adds it to the rolling stats and broadcasts it to all connected WebSocket
    and SSE clients, exactly like the Wikimedia stream pump does.
    """
    body = await request.json()
    event = body if isinstance(body, dict) else body.get("event", {})
    await reader.broadcast(event)
    return {"status": "ok", "events": stats.total()}

