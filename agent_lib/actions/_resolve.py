# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Shared reference-resolution helper for Action API modules.

Not an action module itself — the leading underscore causes load_plugins()
to skip this file, so its contents never appear in the action catalog.
"""
from __future__ import annotations

import json
import logging

from agent_lib.llm import get_adapter

logger = logging.getLogger(__name__)

_SYSTEM = """\
You are a reference resolver. Given a natural-language reference and a numbered
list of candidates, identify which candidate the reference most clearly describes.

Output EXACTLY ONE JSON object — no markdown, no explanation, just raw JSON:
  {"index": <0-based integer>}   — if you are confident about the match
  {"index": null}                — if no candidate matches, or the reference is ambiguous

Rules:
- Match on name, description, role, or any meaningful overlap with the reference.
- If two or more candidates fit equally well, output {"index": null}.
- Output ONLY the JSON object, nothing else.
"""


def resolve_by_llm(
    reference: str,
    candidates: list[dict],
    label_fields: list[str],
    caller_email: str,  # noqa: ARG001 — passed for future ACL filtering
) -> dict | None:
    """Given a natural-language reference and a small list of candidate dicts,
    ask the LLM which one (if any) the reference clearly identifies.

    candidates: list of dicts, each carrying the fields in label_fields.
    label_fields: which fields from each candidate to show the LLM
                  (e.g. ["uid", "display_name", "description"]).

    Returns the matched candidate dict, or None if no confident match.
    """
    if not candidates:
        return None

    # Build a compact numbered listing
    lines = []
    for i, c in enumerate(candidates):
        parts = [str(c.get(f, "")) for f in label_fields if c.get(f)]
        lines.append(f"{i}. {' | '.join(parts)}")
    listing = "\n".join(lines)

    user_msg = f'Reference: "{reference}"\n\nCandidates:\n{listing}'

    adapter = get_adapter()
    try:
        raw = adapter.complete([
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": user_msg},
        ])
        # Strip markdown fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        idx = data.get("index")
        if idx is None:
            return None
        idx = int(idx)
        if 0 <= idx < len(candidates):
            return candidates[idx]
        logger.warning("resolve_by_llm: index %d out of range (len=%d)", idx, len(candidates))
        return None
    except Exception as exc:
        logger.warning("resolve_by_llm: failed (%s), returning None", exc)
        return None
