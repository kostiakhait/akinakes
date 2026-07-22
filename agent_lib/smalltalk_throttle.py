# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Per-room daily smalltalk throttle.

Tracks how many times each room has received a smalltalk reply today.
Limit is configurable per-agent via agent.toml `[agent] smalltalk_daily_limit`.
Default: 3.
"""
from __future__ import annotations

import logging
import os
from collections import defaultdict
from datetime import date, timezone
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ImportError:
    try:
        import tomli as tomllib  # pip install tomli
    except ImportError:
        tomllib = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_DEFAULT_LIMIT = 3


def _load_limit(agent_dir: str | Path) -> int:
    if tomllib is None:
        return _DEFAULT_LIMIT
    toml_path = Path(agent_dir) / "agent.toml"
    try:
        with open(toml_path, "rb") as f:
            data = tomllib.load(f)
        limit = data.get("agent", {}).get("smalltalk_daily_limit", _DEFAULT_LIMIT)
        return int(limit)
    except Exception:
        return _DEFAULT_LIMIT


class SmallTalkThrottle:
    """Thread-safe per-room daily counter.

    Usage:
        throttle = SmallTalkThrottle(agent_dir=AGENT_DIR)
        if throttle.allow(room_id):
            # execute smalltalk
    """

    def __init__(self, agent_dir: str | Path, limit: int | None = None):
        self._limit = limit if limit is not None else _load_limit(agent_dir)
        # {date: {room_id: count}}
        self._counts: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    def allow(self, room_id: str) -> bool:
        """Return True and increment counter if limit not yet reached today."""
        today = date.today()
        self._counts[today][room_id] += 1
        count = self._counts[today][room_id]
        if count > self._limit:
            logger.debug(
                "smalltalk throttled for room %s (count=%d, limit=%d)",
                room_id, count, self._limit,
            )
            return False
        return True

    def reset(self, room_id: str) -> None:
        """Remove today's counter for a room (for testing)."""
        today = date.today()
        self._counts[today].pop(room_id, None)
