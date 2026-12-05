"""Backend tests for WikiPulse rolling statistics and wiki filtering.

Uses the bundled ``sample_events.jsonl`` (2,000 recorded Wikimedia
recent-change events) so the suite runs fully offline and deterministically.
``RollingStats.reference_time`` is pinned to the latest event timestamp so the
sliding windows are reproducible regardless of wall-clock time.
"""

from __future__ import annotations

import json
import os

import pytest

from app.stats import RollingStats

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
SAMPLE_FILE = os.path.join(REPO_ROOT, "sample_events.jsonl")


def load_events() -> list[dict]:
    events: list[dict] = []
    with open(SAMPLE_FILE) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                # The sample file deliberately contains one malformed line.
                continue
    return events


def count_raw_lines() -> int:
    with open(SAMPLE_FILE) as f:
        return sum(1 for line in f if line.strip())


def load_events() -> list[dict]:
    events: list[dict] = []
    with open(SAMPLE_FILE) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                # The sample file deliberately contains one malformed line.
                continue
    return events


@pytest.fixture
def stats() -> RollingStats:
    events = load_events()
    assert count_raw_lines() == 2000, "sample_events.jsonl should record 2,000 events"
    assert len(events) == 1999, f"expected 1,999 parseable events (1 malformed line), got {len(events)}"
    s = RollingStats(retention_seconds=600)
    # Anchor the sliding window to the latest event so results are stable.
    latest = max(float(e.get("timestamp") or 0) for e in events)
    latest = latest / 1000.0 if latest > 1e12 else latest
    s.reference_time = latest
    s.add_many(events)
    return s


def test_sample_event_count(stats: RollingStats) -> None:
    assert count_raw_lines() == 2000


def test_edits_per_minute_is_nonnegative_int(stats: RollingStats) -> None:
    epm = stats.edits_per_minute()
    assert isinstance(epm, int)
    assert epm >= 0


def test_top_pages_returns_up_to_ten(stats: RollingStats) -> None:
    top = stats.top_pages(window_minutes=5, limit=10)
    assert len(top) <= 10
    # Sorted descending by count.
    assert all(top[i][1] >= top[i + 1][1] for i in range(len(top) - 1))
    for title, count in top:
        assert isinstance(title, str)
        assert isinstance(count, int) and count >= 1


def test_wiki_counts_include_known_wikis(stats: RollingStats) -> None:
    counts = stats.wiki_counts()
    assert isinstance(counts, dict)
    assert sum(counts.values()) == stats.total()
    # enwiki dominates the sample recording.
    assert counts.get("enwiki", 0) > 0


def test_wiki_filtering_matches_stats(stats: RollingStats) -> None:
    """Filtering by wiki must agree with per-wiki counts."""
    counts = stats.wiki_counts()
    for wiki, expected in counts.items():
        matching = sum(1 for _, ev in stats.events if ev.get("wiki", "") == wiki)
        assert matching == expected, f"wiki {wiki}: {matching} != {expected}"


def test_top_pages_dedupes_by_title_within_window(stats: RollingStats) -> None:
    top = stats.top_pages(window_minutes=5, limit=10)
    titles = [t for t, _ in top]
    assert len(titles) == len(set(titles))


def test_empty_stats() -> None:
    s = RollingStats()
    s.reference_time = 1_795_000_000.0
    assert s.edits_per_minute() == 0
    assert s.top_pages() == []
    assert s.wiki_counts() == {}
    assert s.total() == 0
