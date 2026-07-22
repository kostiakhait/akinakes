# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Fetch and format room chat history for LLM context injection.

Usage:
    history = fetch_and_format(
        room_id, before_seq=seq,
        http_client=_http, names=_names,
    )
    # inject into system prompt or pass to SkillMatcher
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

import httpx

logger = logging.getLogger(__name__)

_DEFAULT_CHAT_URL = os.getenv("CHAT_SERVICE_URL", "http://localhost:8004")
_AGENT_EMAIL      = "agent_history_reader@akinakes.internal"

HEAD_DEFAULT = 10
TAIL_DEFAULT = 30
MAX_CHARS_DEFAULT = 12_000


def _fmt_ts(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("[%Y-%m-%d %H:%M:%S]")
    except Exception:
        return "[?]"


def _sender_label(msg: dict, names: dict[str, str]) -> str:
    uid = msg.get("sender_uid", "?")
    if msg.get("sender_type") == "agent":
        return names.get(uid, uid)
    return uid


def _format_message(msg: dict, names: dict[str, str]) -> str:
    ts = _fmt_ts(msg.get("created_at", ""))
    sender = _sender_label(msg, names)
    payload = msg.get("payload", {})
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}
    text = payload.get("text", "")
    return f"{ts} {sender}: {text}"


def _fetch_all_before(
    room_id: str,
    before_seq: int | None,
    chat_url: str,
    client: httpx.Client,
) -> list[dict]:
    """Paginate GET /rooms/{room_id}/messages and return messages.

    If before_seq is None, returns ALL messages in the room.
    If before_seq is an int, returns only messages with seq < before_seq.
    """
    messages: list[dict] = []
    after_seq = 0

    while True:
        try:
            r = client.get(
                f"{chat_url}/rooms/{room_id}/messages",
                params={"after_seq": after_seq, "limit": 200},
                headers={"X-User-Email": _AGENT_EMAIL},
                timeout=10,
            )
            if r.status_code != 200:
                logger.warning("chat_history: GET messages returned %s", r.status_code)
                break
            data = r.json()
        except Exception as exc:
            logger.warning("chat_history: fetch failed: %s", exc)
            break

        batch = data.get("messages", [])
        if not batch:
            break

        for m in batch:
            if before_seq is None or m.get("seq", 0) < before_seq:
                messages.append(m)

        last_seq = data.get("last_seq", 0)
        if (before_seq is not None and last_seq >= before_seq) or len(batch) < 200:
            break
        after_seq = last_seq

    return messages


def fetch_and_format(
    room_id: str,
    before_seq: int | None = None,
    chat_url: str | None = None,
    http_client: httpx.Client | None = None,
    names: dict[str, str] | None = None,
    max_chars: int = MAX_CHARS_DEFAULT,
    head: int = HEAD_DEFAULT,
    tail: int = TAIL_DEFAULT,
) -> str:
    """Return formatted chat history (middle-out compressed) for LLM injection.

    If before_seq is None (default), returns ALL messages currently in the room —
    giving the agent the maximally complete context at the moment it is triggered.
    If before_seq is set, only messages with seq < before_seq are included.

    Returns empty string if no history or on error.
    """
    url = (chat_url or _DEFAULT_CHAT_URL).rstrip("/")
    names = names or {}

    _close = False
    if http_client is None:
        http_client = httpx.Client(timeout=10.0)
        _close = True

    try:
        raw_msgs = _fetch_all_before(room_id, before_seq, url, http_client)
    finally:
        if _close:
            http_client.close()

    if not raw_msgs:
        return ""

    lines = [_format_message(m, names) for m in raw_msgs]

    if len(lines) > head + tail:
        omitted = len(lines) - head - tail
        lines = (
            lines[:head]
            + [f"[... {omitted} messages omitted ...]"]
            + lines[-tail:]
        )

    text = "\n".join(lines)
    if len(text) > max_chars:
        # Trim from the front, keep the most recent messages
        text = text[-max_chars:]

    return text
