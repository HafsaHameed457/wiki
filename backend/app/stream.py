"""Wikimedia recent-change stream reader with broadcast to WS/SSE subscribers.

Connects to https://stream.wikimedia.org/v2/stream/recentchange (Server-Sent
Events) and replays ``sample_events.jsonl`` when the live stream is unreachable
or when ``WIKIPULSE_OFFLINE=1``.

Each subscriber (WebSocket or SSE) gets its own :class:`asyncio.Queue` and a
dedicated drain task, so broadcasting never blocks on a slow client and the
pump is not flooded with fire-and-forget send tasks.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import AsyncGenerator

import httpx

STREAM_URL = "https://stream.wikimedia.org/v2/stream/recentchange"
HEADERS = {"User-Agent": "WikiPulse/0.1 (take-home assessment)"}

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_FILE = os.environ.get(
    "WIKIPULSE_SAMPLE_FILE", os.path.join(HERE, "..", "..", "sample_events.jsonl")
)


class StreamReader:
    def __init__(self, stats, offline: bool = False, sample_file: str = SAMPLE_FILE) -> None:
        self.stats = stats
        self.offline = offline
        self.sample_file = sample_file
        # One queue per subscriber; drain tasks push to the network.
        self.ws_queues: dict = {}  # WebSocket -> asyncio.Queue[str]
        self.sse_queues: list[asyncio.Queue[str]] = []
        self._drain_tasks: dict = {}  # WebSocket -> asyncio.Task
        self._task: asyncio.Task | None = None

    # ---------------------------------------------------------------- sources
    async def events(self) -> AsyncGenerator[dict, None]:
        if self.offline:
            async for event in self._read_sample():
                yield event
        else:
            async for event in self._read_live():
                yield event

    async def _read_live(self) -> AsyncGenerator[dict, None]:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                async with client.stream("GET", STREAM_URL, headers=HEADERS) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if line.startswith("data:"):
                            try:
                                yield json.loads(line[5:])
                            except Exception:
                                continue
        except Exception:
            # Live stream unavailable (offline environment / blocked / 403):
            # fall back to replaying the recorded sample so the dashboard works.
            self.offline = True
            async for event in self._read_sample():
                yield event

    async def _read_sample(self) -> AsyncGenerator[dict, None]:
        while True:
            yielded = False
            try:
                with open(self.sample_file) as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            yield json.loads(line)
                        except Exception:
                            # Skip malformed lines (the sample contains one).
                            continue
                        yielded = True
                        await asyncio.sleep(0)
            except FileNotFoundError:
                await asyncio.sleep(1)
                continue
            if not yielded:
                await asyncio.sleep(1)
            else:
                # Loop the recording so the live demo never goes stale.
                await asyncio.sleep(0.5)

    # -------------------------------------------------------------- subscribers
    def add_ws(self, ws) -> None:
        q: asyncio.Queue[str] = asyncio.Queue()
        self.ws_queues[ws] = q
        self._drain_tasks[ws] = asyncio.create_task(self._drain_ws(ws, q))

    def remove_ws(self, ws) -> None:
        task = self._drain_tasks.pop(ws, None)
        if task is not None:
            task.cancel()
        self.ws_queues.pop(ws, None)

    async def _drain_ws(self, ws, q: asyncio.Queue[str]) -> None:
        try:
            while True:
                payload = await q.get()
                await ws.send_text(payload)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Client disconnected; removal is handled by the endpoint.
            pass

    def add_sse(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue()
        self.sse_queues.append(q)
        return q

    def remove_sse(self, q: asyncio.Queue[str]) -> None:
        if q in self.sse_queues:
            self.sse_queues.remove(q)

    # --------------------------------------------------------------- broadcast
    async def broadcast(self, event: dict) -> None:
        self.stats.add(event)
        # In offline/demo mode anchor the rolling window to the latest event
        # so the replayed recording looks "live" instead of stale.
        if self.offline:
            ts = event.get("timestamp")
            try:
                ts = float(ts)
            except (TypeError, ValueError):
                ts = None
            if ts is not None:
                if ts > 1e12:
                    ts /= 1000.0
                if self.stats.reference_time is None or ts > self.stats.reference_time:
                    self.stats.reference_time = ts
        payload = json.dumps(event)

        dead_ws: list = []
        for ws in list(self.ws_queues):
            try:
                self.ws_queues[ws].put_nowait(payload)
            except Exception:
                dead_ws.append(ws)
        for ws in dead_ws:
            self.remove_ws(ws)

        dead_sse: list[asyncio.Queue[str]] = []
        for q in list(self.sse_queues):
            try:
                q.put_nowait(payload)
            except Exception:
                dead_sse.append(q)
        for q in dead_sse:
            self.remove_sse(q)
