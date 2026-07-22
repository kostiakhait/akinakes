# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Generic LLM-driven skill matcher.

Given an agent's description and its list of Skill objects, decides which skill
(if any) matches an incoming message and extracts the parameters.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from agent_lib.skill_loader import Skill

logger = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)

_SYSTEM_TEMPLATE = """\
You are: {agent_description}

{history_block}You have the following skills:

{skill_catalog}
Given the LAST MESSAGE below, decide which skill (if any) applies and extract \
parameter values from the message text. Use the chat history for context only.

If a skill applies, respond with ONLY this JSON (no explanation, no markdown):
{{"skill": "<skill-name>", "params": {{"param": "value"}}}}

If no skill applies, respond with ONLY: null"""


def _format_catalog(skills: list[Skill]) -> str:
    parts = []
    for s in skills:
        lines = [f"--- {s.name} ---", f"Trigger: {s.trigger}"]
        if s.parameters:
            param_lines = []
            for p in s.parameters:
                req = "required" if p.required else "optional"
                desc = f": {p.description}" if p.description else ""
                param_lines.append(f"  - {p.name} ({req}){desc}")
            lines.append("Parameters:\n" + "\n".join(param_lines))
        else:
            lines.append("Parameters: (none)")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _strip_fences(text: str) -> str:
    m = _FENCE_RE.search(text)
    return m.group(1).strip() if m else text.strip()


@dataclass
class SkillMatch:
    skill_name: str
    params: dict


class SkillMatcher:
    def __init__(self, agent_description: str, skills: list[Skill]) -> None:
        self._description = agent_description
        self._skills = skills
        self._skill_names = {s.name for s in skills}

    def match(self, message: str, adapter, history: str = "") -> SkillMatch | None:
        """Return a SkillMatch if a skill applies to *message*, else None.

        Pass *history* (formatted by chat_history.fetch_and_format) to give the
        LLM context for better intent disambiguation.
        """
        if not self._skills:
            return None

        catalog = _format_catalog(self._skills)
        history_block = (
            f"Chat history (most recent messages before this one):\n"
            f"{history}\n\n"
            "Before deciding whether to match a skill, ask yourself:\n"
            "1. Have I (this agent) already replied in this conversation?\n"
            "2. Has everything I could contribute already been said — by me or by another agent?\n"
            "If yes to both — return null. Only respond if you can add genuinely new "
            "information or perform an action that has not already been handled.\n\n"
            if history else ""
        )
        system = _SYSTEM_TEMPLATE.format(
            agent_description=self._description,
            history_block=history_block,
            skill_catalog=catalog,
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user",   "content": message},
        ]

        try:
            raw = adapter.complete(messages)
        except Exception as exc:
            logger.error("skill_matcher: LLM call failed: %s", exc)
            return None

        clean = _strip_fences(raw)

        if clean.lower() == "null" or not clean:
            return None

        try:
            data = json.loads(clean)
        except json.JSONDecodeError:
            logger.warning("skill_matcher: invalid JSON from LLM: %r", clean[:120])
            return None

        if not isinstance(data, dict):
            return None

        skill_name = data.get("skill")
        if not skill_name or skill_name not in self._skill_names:
            if skill_name:
                logger.warning("skill_matcher: LLM returned unknown skill %r", skill_name)
            return None

        return SkillMatch(
            skill_name=skill_name,
            params=data.get("params") or {},
        )
