# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Runtime scope matching for agent message intake."""
from __future__ import annotations

from typing import Any, List


def match_scope(scope: List[dict[str, Any]], room_id: str) -> bool:
    """Return True if room_id falls within at least one scope entry.

    Rules per entry:
      - room_id == "all"            → always matches
      - entry.room_id == room_id    → exact match
      - recursive and room_id starts with entry.room_id + "/" → sub-room match
    """
    for entry in scope:
        entry_room = entry.get("room_id", "")
        recursive  = entry.get("recursive", False)

        if entry_room == "all":
            return True
        if entry_room == room_id:
            return True
        if recursive and room_id.startswith(entry_room + "/"):
            return True

    return False
