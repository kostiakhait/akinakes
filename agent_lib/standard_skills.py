# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Shared implementations for the five standard skills every agent has.

Usage:
    from agent_lib.standard_skills import make_standard_functions, copy_standard_skills

    # In agent handlers.py:
    FUNCTION_TABLE = {
        **make_standard_functions(AGENT_UID, SKILLS_DIR, DISPLAY_NAME),
        "my_skill": my_fn,
    }
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Callable

from agent_lib.skill_loader import load_skills

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "skill_templates"


def copy_standard_skills(skills_dir: Path) -> None:
    """Copy standard skill MD templates into *skills_dir* (skip if already present)."""
    skills_dir.mkdir(parents=True, exist_ok=True)
    for src in _TEMPLATES_DIR.glob("*.md"):
        dst = skills_dir / src.name
        if not dst.exists():
            shutil.copy2(src, dst)


def make_standard_functions(
    agent_uid: str,
    skills_dir: Path,
    display_name: str,
) -> dict[str, Callable]:
    """Return a function-table dict with implementations for all 5 standard skills."""

    def introduce_self(params: dict, ctx) -> None:
        from agent_lib.llm import get_adapter
        from agent_lib.agent_names import gender_hint as _gender_hint

        text = params.get("_text", "")

        _meta = {"introduce_self", "add_skill", "remove_skill", "replace_skill", "get_skill", "smalltalk"}
        all_skills = load_skills(skills_dir)
        caps = "; ".join(
            s.description.splitlines()[0]
            for s in all_skills
            if s.name not in _meta and s.description
        ) or "various workspace tasks"

        system = (
            f"You are {display_name}. {_gender_hint(agent_uid)} "
            f"Your capabilities: {caps}. "
            "Someone has asked who you are or asked you to introduce yourself. "
            "Respond in the SAME language the user used. "
            "Keep it to 2-3 sentences, warm and friendly. "
            "State your name and briefly what you do in plain, natural language. "
            "Do NOT mention internal skill names, UIDs, or technical identifiers. "
            "Do NOT use bullet lists — write natural prose."
        )
        try:
            reply = get_adapter().complete([
                {"role": "system", "content": system},
                {"role": "user",   "content": text or "Who are you?"},
            ])
        except Exception:
            reply = f"Hi! I'm {display_name}."
        ctx.reply_fn(reply)

    def _resolve_skill_name(ref: str) -> str | None:
        """Find the best-matching skill file for a natural-language reference.

        Tries exact filename match first, then asks the LLM to pick from the list.
        Used by get_skill/remove_skill/replace_skill where the skill must already exist.
        """
        ref = ref.strip()
        exact = ref.replace(" ", "_")
        if (skills_dir / f"{exact}.md").exists():
            return exact
        names = [p.stem for p in skills_dir.glob("*.md")]
        if not names:
            return None
        from agent_lib.actions._resolve import resolve_by_llm
        matched = resolve_by_llm(
            reference=ref,
            candidates=[{"name": n} for n in names],
            label_fields=["name"],
            caller_email="",
        )
        return matched["name"] if matched else None

    def add_skill(params: dict, ctx) -> None:
        # "skill_name" is the new canonical name; fall back to "name" for old templates
        name = (params.get("skill_name") or params.get("name") or "").strip().replace(" ", "_")
        content = (params.get("content") or "").strip()
        if not name or not content:
            ctx.reply_fn("Please provide both a skill name and its Markdown content.")
            return
        path = skills_dir / f"{name}.md"
        path.write_text(content, encoding="utf-8")
        ctx.reply_fn(f"Added skill **{name}**.")

    def remove_skill(params: dict, ctx) -> None:
        # "skill_reference" is the new param name; "name" is the old one
        ref = (params.get("skill_reference") or params.get("name") or "").strip()
        name = _resolve_skill_name(ref)
        if not name:
            ctx.reply_fn(f"Skill matching {ref!r} not found.")
            return
        (skills_dir / f"{name}.md").unlink()
        ctx.reply_fn(f"Removed skill **{name}**.")

    def replace_skill(params: dict, ctx) -> None:
        ref = (params.get("skill_reference") or params.get("name") or "").strip()
        content = (params.get("content") or "").strip()
        if not ref or not content:
            ctx.reply_fn("Please provide both a skill reference and new Markdown content.")
            return
        name = _resolve_skill_name(ref) or ref.replace(" ", "_")
        path = skills_dir / f"{name}.md"
        existed = path.exists()
        path.write_text(content, encoding="utf-8")
        ctx.reply_fn(f"{'Replaced' if existed else 'Created'} skill **{name}**.")

    def get_skill(params: dict, ctx) -> None:
        ref = (params.get("skill_reference") or params.get("name") or "").strip()
        name = _resolve_skill_name(ref)
        if not name:
            ctx.reply_fn(f"Skill matching {ref!r} not found.")
            return
        ctx.reply_fn(f"**{name}**:\n\n```markdown\n{(skills_dir / f'{name}.md').read_text(encoding='utf-8')}\n```")

    def memory_recall(params: dict, ctx) -> None:
        from agent_lib.actions import memory as _mem
        from agent_lib.llm import get_adapter

        query = params.get("query") or params.get("_text", "")
        if not query:
            return

        scope = params.get("scope", "hierarchical")
        results = _mem.recall(query=query, caller_email=ctx.sender_uid, scope=scope)

        if not results:
            # Empty result or MemoryAgent down — stay silent per skill spec
            return

        parts = []
        for r in results[:5]:
            title   = r.get("title", "")
            snippet = r.get("synopsis") or r.get("excerpt", "")
            if title and snippet:
                parts.append(f"[{title}]: {snippet}")
            elif snippet:
                parts.append(snippet)

        text    = params.get("_text", "")
        history = params.get("_history", "")
        history_block = f"\nCHAT HISTORY:\n{history}\n" if history else ""

        system = (
            "You are a helpful assistant. Use the retrieved content below to answer "
            "the user's question. Cite source document titles where relevant. "
            "If the retrieved content does not fully answer the question, supplement "
            "with your own knowledge and indicate which part comes from training data."
        )
        user_msg = (
            f"Question: {text}{history_block}\n\n"
            f"Retrieved content:\n" + "\n\n".join(parts)
        )

        try:
            reply = get_adapter().complete([
                {"role": "system", "content": system},
                {"role": "user",   "content": user_msg},
            ])
        except Exception as exc:
            logger.error("memory_recall compose failed: %s", exc)
            reply = "\n".join(parts)

        ctx.reply_fn(reply)

    return {
        "introduce_self": introduce_self,
        "add_skill":      add_skill,
        "remove_skill":   remove_skill,
        "replace_skill":  replace_skill,
        "get_skill":      get_skill,
        "memory_recall":  memory_recall,
    }
