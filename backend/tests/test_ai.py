"""AI feature tests: pulse summary and vandalism flagging.

These tests run fully offline with mocked LLM calls. No real LLM provider is
contacted, and no API key is required. A single live LLM call (only when a key
is exported into the environment) is performed manually at final verification,
never here and never committed.
"""

from __future__ import annotations

from types import SimpleNamespace

import app.ai as ai


def _fake_llm(text: str):
    def _fake(system: str, user: str) -> str:
        return text
    return _fake


def test_pulse_summary_uses_llm(monkeypatch):
    monkeypatch.setattr(ai, "_llm_chat", _fake_llm("Trending: edits to Mars and Renewable energy."))
    events = [
        {"title": "Mars", "wiki": "enwiki", "user": "A", "comment": "x", "bot": False},
        {"title": "Renewable energy", "wiki": "enwiki", "user": "B", "comment": "y", "bot": True},
    ]
    assert ai.pulse_summary(events) == "Trending: edits to Mars and Renewable energy."


def test_pulse_summary_falls_back_without_llm(monkeypatch):
    monkeypatch.setattr(ai, "_llm_chat", lambda *a, **k: None)
    events = [
        {"title": "Mars", "wiki": "enwiki", "user": "Editor1", "comment": "Reorganised headings", "bot": False},
        {"title": "Mars", "wiki": "enwiki", "user": "Editor1", "comment": "fix typo", "bot": False},
        {"title": "Solar energy", "wiki": "enwiki", "user": "Bot1", "comment": "copyedit", "bot": True},
    ]
    summary = ai.pulse_summary(events)
    assert isinstance(summary, str) and len(summary) > 0
    assert "enwiki" in summary
    assert "3 edits" in summary or "3" in summary


def test_vandalism_flag_uses_llm(monkeypatch):
    monkeypatch.setattr(
        ai,
        "_llm_chat",
        _fake_llm("FLAGGED: blanking the page content"),
    )
    edit = {"title": "Foo", "wiki": "enwiki", "user": "V", "comment": "remove all", "length": {"old": 100, "new": 0}}
    result = ai.vandalism_flag(edit)
    assert result["flagged"] is True
    assert result["reason"] == "blanking the page content"


def test_vandalism_flag_not_flagged_llm(monkeypatch):
    monkeypatch.setattr(
        ai,
        "_llm_chat",
        _fake_llm("NOT FLAGGED: ordinary copyedit"),
    )
    edit = {"title": "Foo", "wiki": "enwiki", "user": "V", "comment": "copyedit", "bot": False}
    result = ai.vandalism_flag(edit)
    assert result["flagged"] is False


def test_vandalism_heuristic_blanking():
    edit = {
        "title": "Foo",
        "wiki": "enwiki",
        "user": "BadUser",
        "comment": "",
        "length": {"old": 100, "new": 0},
        "bot": False,
    }
    result = ai.vandalism_flag(edit)
    assert result["flagged"] is True
    assert "blanked" in result["reason"]


def test_vandalism_heuristic_normal():
    edit = {"title": "Mars", "wiki": "enwiki", "user": "Editor", "comment": "fix typo", "bot": False}
    result = ai.vandalism_flag(edit)
    assert result["flagged"] is False
    assert result["reason"] == "looks like a normal edit"


def test_pulse_summary_empty():
    assert ai.pulse_summary([]) == "No edits in the last window."
