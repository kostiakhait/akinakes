# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Shared context formatting utilities for agent LLM prompts."""
from __future__ import annotations


def format_attachments(attachments: list) -> str:
    """Format attachment list into a text block for LLM context. Returns "" if empty."""
    if not attachments:
        return ""

    lines = []
    for i, att in enumerate(attachments, 1):
        kind     = att.get("kind", "file")
        filename = att.get("filename") or att.get("url", "").rsplit("/", 1)[-1] or "unknown"
        desc     = att.get("description", "").strip()

        entry = f"{i}. [{kind}] {filename}"
        if desc:
            entry += f"\n   Description: {desc}"
        lines.append(entry)

    if not lines:
        return ""

    return "ATTACHMENTS IN THIS MESSAGE:\n" + "\n".join(lines)
