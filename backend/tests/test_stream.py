"""Tests for the stream reader: offline replay and broadcast delivery."""

from __future__ import annotations

import asyncio
import json
import os

import pytest

from app.stats import RollingStats
from app.stream import StreamReader

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
SAMPLE_FILE = os.path.join(REPO_ROOT, "sample_events.jsonl")


class FakeWS:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False

    async def send_text(self, payload: str) -> None:
        self.sent.append(payload)

    async def receive_text(self) -> str:
        while not self.closed:
            await asyncio.sleep(0.1)
        raise asyncio.CancelledError()


def _reader() -> StreamReader:
    s = RollingStats(retention_seconds=600)
    s.reference_time = 1_794_997_000.0
    return StreamReader(s, offline=True, sample_file=SAMPLE_FILE)


@pytest.mark.asyncio
async def test_offline_replay_yields_events() -> None:
    reader = _reader()
    seen = 0
    async for event in reader.events():
        seen += 1
        if seen >= 5:
            break
    assert seen == 5


@pytest.mark.asyncio
async def test_broadcast_delivers_to_ws_and_sse() -> None:
    reader = _reader()
    ws = FakeWS()
    reader.add_ws(ws)
    sse_q = reader.add_sse()

    event = {
        "title": "Test Page",
        "wiki": "enwiki",
        "user": "Editor",
        "comment": "hello",
        "timestamp": 1_794_996_700,
        "type": "edit",
    }
    await reader.broadcast(event)
    # Let the drain task flush.
    await asyncio.sleep(0.1)

    assert len(ws.sent) == 1
    assert json.loads(ws.sent[0])["title"] == "Test Page"

    payload = await asyncio.wait_for(sse_q.get(), timeout=1)
    assert json.loads(payload)["title"] == "Test Page"

    reader.remove_ws(ws)
    reader.remove_sse(sse_q)
