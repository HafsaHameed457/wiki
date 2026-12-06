"""Rolling statistics over recent-change events.

All time windows are computed relative to a reference time, which defaults to
the wall clock but can be overridden (``reference_time``) so the behaviour is
deterministic in tests and when replaying the recorded sample file.
"""

from __future__ import annotations

import collections
import time
from typing import Iterable


class RollingStats:
    """Sliding-window stats over Wikimedia recent-change events.

    Events are stored as (timestamp, event) tuples where timestamp is epoch
    seconds.  Windows slide relative to ``reference_time`` (or wall clock).
    A hard cap on total stored events prevents unbounded memory growth when
    the stream loops in offline/demo mode.
    """

    def __init__(self, retention_seconds: int = 600, max_events: int = 2000) -> None:
        self.events: collections.deque[tuple[float, dict]] = collections.deque()
        self.retention_seconds = retention_seconds
        self.max_events = max_events
        # Override for deterministic tests; None means wall clock.
        self.reference_time: float | None = None

    # ------------------------------------------------------------------ time
    def _now(self) -> float:
        if self.reference_time is not None:
            return self.reference_time
        return time.time()

    # ---------------------------------------------------------------- ingest
    def add(self, event: dict) -> None:
        ts = event.get("timestamp")
        ts = self._normalize_ts(ts)
        if ts is None:
            ts = self._now()
        self.events.append((ts, event))
        self._prune()

    @staticmethod
    def _normalize_ts(ts) -> float | None:
        """Coerce a raw event timestamp to epoch seconds.

        Handles missing values, timestamps already in seconds, and timestamps
        recorded in milliseconds (divides by 1000 when > 1e12).
        """
        if ts is None:
            return None
        try:
            ts = float(ts)
        except (TypeError, ValueError):
            return None
        if ts > 1e12:  # milliseconds -> seconds
            ts /= 1000.0
        return ts

    def add_many(self, events: Iterable[dict]) -> None:
        for event in events:
            self.add(event)

    def _prune(self) -> None:
        cutoff = self._now() - self.retention_seconds
        while self.events and self.events[0][0] < cutoff:
            self.events.popleft()
        # Hard cap on total events to prevent unbounded memory growth when the
        # stream loops (offline/demo mode anchors the window to the latest
        # event, so time-based pruning alone would never fire).
        while len(self.events) > self.max_events:
            self.events.popleft()

    def _snapshot(self) -> list[tuple[float, dict]]:
        """Return a copy of the event deque so reads never race with writes.

        FastAPI runs sync endpoints in a threadpool, while the stream pump
        appends to the deque on the event-loop thread. Iterating the live deque
        while it is being appended raises ``RuntimeError: deque mutated during
        iteration``; snapshotting avoids that without a lock.
        """
        return list(self.events)

    # ------------------------------------------------------------------ read
    def edits_per_minute(self) -> int:
        """Number of edits in the last 60 seconds (edits per minute)."""
        now = self._now()
        cutoff = now - 60
        return sum(1 for ts, _ in self._snapshot() if ts >= cutoff)

    def top_pages(self, window_minutes: int = 5, limit: int = 10) -> list[tuple[str, int]]:
        """Top ``limit`` most-edited page titles in the last window."""
        now = self._now()
        cutoff = now - window_minutes * 60
        counts: collections.Counter[str] = collections.Counter()
        for ts, ev in self._snapshot():
            if ts >= cutoff:
                counts[ev.get("title", "")] += 1
        return counts.most_common(limit)

    def wiki_counts(self, window_minutes: int | None = None) -> dict[str, int]:
        """Edit count per wiki, optionally within the last window."""
        now = self._now()
        cutoff = None if window_minutes is None else now - window_minutes * 60
        counts: collections.Counter[str] = collections.Counter()
        for ts, ev in self._snapshot():
            if cutoff is None or ts >= cutoff:
                counts[ev.get("wiki", "")] += 1
        return dict(counts)

    def total(self) -> int:
        return len(self.events)
