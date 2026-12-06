"""AI features: pulse summary and vandalism flagging.

An LLM call is made only when a provider key is present in the environment
(ANTHROPIC_API_KEY, OPENAI_API_KEY, or GROQ_API_KEY).  The key is read from
``os.environ`` at call time, never logged or printed.  When no key is available
(or the LLM call fails) a deterministic local heuristic is used so the feature
still works offline and in tests.
"""

from __future__ import annotations

import collections
import json
import os
import time
from typing import Any

import httpx

# Provider selection order.  Only the provider whose key is present is used.
PROVIDERS = ("groq", "anthropic", "openai")


def _provider_key(provider: str) -> str | None:
    if provider == "groq":
        return os.environ.get("GROQ_API_KEY")
    if provider == "anthropic":
        return os.environ.get("ANTHROPIC_API_KEY")
    if provider == "openai":
        return os.environ.get("OPENAI_API_KEY")
    return None


def _llm_chat(system: str, user: str, timeout: float = 20.0) -> str | None:
    """Best-effort LLM chat.  Returns text or None when no key / call fails."""
    for provider in PROVIDERS:
        key = _provider_key(provider)
        if not key:
            continue
        try:
            if provider == "groq":
                return _groq(system, user, key, timeout)
            if provider == "anthropic":
                return _anthropic(system, user, key, timeout)
            return _openai(system, user, key, timeout)
        except Exception:
            # Try the next provider; swallow so the caller sees a clean None.
            continue
    return None


def _anthropic(system: str, user: str, key: str, timeout: float) -> str:
    import json

    payload = {
        "model": "claude-3-haiku-20240307",
        "max_tokens": 300,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    return "".join(block.get("text", "") for block in data.get("content", []))


def _openai(system: str, user: str, key: str, timeout: float) -> str:
    import json

    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.3,
        "max_tokens": 300,
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"]


def _groq(system: str, user: str, key: str, timeout: float) -> str:
    import json

    # NOTE: the requested model ``llama-3.3-70b-versatile`` is not available on
    # this Groq key/account (it returns 404 model_not_found).  Fall back to a
    # confirmed-available model, overridable via the GROQ_MODEL env var.
    model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.3,
        "max_tokens": 300,
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"]


# ---------------------------------------------------------------- heuristics
VANDALISM_HINTS = (
    "revert", "vandal", "spam", "blank", "blanking", "nonsense", "gibberish",
    "test edit", "delete all", "remove content",
)


def _heuristic_summary(events: list[dict]) -> str:
    total = len(events)
    if total == 0:
        return "No edits in the last window."
    wikis: dict[str, int] = {}
    users: dict[str, int] = {}
    bots = 0
    for ev in events:
        wikis[ev.get("wiki", "?")] = wikis.get(ev.get("wiki", "?"), 0) + 1
        users[ev.get("user", "?")] = users.get(ev.get("user", "?"), 0) + 1
        if ev.get("bot"):
            bots += 1
    top_wiki = max(wikis, key=wikis.get) if wikis else "?"
    top_user = max(users, key=users.get) if users else "?"
    pages = [ev.get("title", "") for ev in events if ev.get("title")]
    sample = ", ".join(pages[:5]) or "no titled edits"
    return (
        f"{total} edits tracked; {top_wiki} is the most active wiki. "
        f"{top_user} is the top editor ({users[top_user]} edit(s)), {bots} edit(s) by bots. "
        f"Recently edited pages: {sample}."
    )


def _heuristic_vandalism(edit: dict) -> dict[str, Any]:
    comment = str(edit.get("comment") or "").lower()
    title = str(edit.get("title") or "")
    flagged = False
    reasons: list[str] = []
    for hint in VANDALISM_HINTS:
        if hint in comment:
            flagged = True
            reasons.append(f"suspicious comment: '{hint}'")
    length = edit.get("length")
    if isinstance(length, dict) and length.get("new", 0) == 0 and length.get("old", 0) > 0:
        flagged = True
        reasons.append("content blanked (old length > 0, new length 0)")
    if edit.get("bot") and not comment:
        flagged = True
        reasons.append("bot edit with empty comment")
    if not flagged and ("user:" in title or title.startswith("Special:")):
        flagged = True
        reasons.append("edit in user/special namespace")
    return {"flagged": flagged, "reason": "; ".join(reasons) if reasons else "looks like a normal edit"}


# ---------------------------------------------------------------- public API
# Backend-side protection against request storms + duplicate work:
#   * in-memory cache keyed by edit content (replayed/duplicate edits are free)
#   * hard cap on LLM vandalism calls per minute -> heuristic fallback beyond it
VANDALISM_CACHE_MAX = int(os.environ.get("VANDALISM_CACHE_MAX", "2000"))
VANDALISM_LLM_PER_MIN = int(os.environ.get("VANDALISM_LLM_PER_MIN", "30"))

_vandalism_cache: "collections.OrderedDict[str, dict]" = collections.OrderedDict()
_vandalism_llm_calls: "collections.deque[float]" = collections.deque()


def _edit_key(edit: dict) -> str:
    try:
        return json.dumps(edit, sort_keys=True, default=str)[:2000]
    except Exception:
        return str(edit)[:2000]


def _llm_vandalism_allowed() -> bool:
    now = time.time()
    while _vandalism_llm_calls and _vandalism_llm_calls[0] < now - 60:
        _vandalism_llm_calls.popleft()
    return len(_vandalism_llm_calls) < VANDALISM_LLM_PER_MIN
def pulse_summary(events: list[dict]) -> str:
    """Short plain-English summary of what is trending right now."""
    llm = _llm_chat(
        system="You summarize Wikipedia recent-change activity in plain English. "
        "Be concise, one short paragraph, no markdown.",
        user=f"Here are {len(events)} recent edits (json): {events[:50]}. "
        "Summarize what is trending right now.",
    )
    if llm:
        return llm
    return _heuristic_summary(events)


def vandalism_flag(edit: dict) -> dict[str, Any]:
    """Flag an edit that looks like vandalism, with a short reason.

    Cached by edit content; LLM vandalism calls are rate-limited per minute
    (falling back to a deterministic heuristic) so a flood of edits can't
    create a flood of backend/LLM requests.
    """
    key = _edit_key(edit)
    cached = _vandalism_cache.get(key)
    if cached is not None:
        _vandalism_cache.move_to_end(key)
        return cached

    result: dict[str, Any]
    if _llm_vandalism_allowed():
        llm = _llm_chat(
            system="You classify a single Wikipedia edit as vandalism or not. "
            "Return exactly: FLAGGED: <short reason> or NOT FLAGGED: <short reason>.",
            user=f"Edit (json): {edit}",
        )
        if llm:
            flagged = llm.strip().lower().startswith("flagged")
            reason = llm.split(":", 1)[1].strip() if ":" in llm else llm.strip()
            result = {"flagged": flagged, "reason": reason}
            _vandalism_llm_calls.append(time.time())
        else:
            result = _heuristic_vandalism(edit)
    else:
        result = _heuristic_vandalism(edit)

    _vandalism_cache[key] = result
    while len(_vandalism_cache) > VANDALISM_CACHE_MAX:
        _vandalism_cache.popitem(last=False)
    return result
