# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Skill file loader — parses agents/<name>/skills/*.md into Skill dataclasses."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class SkillParam:
    name: str
    required: bool
    description: str


@dataclass
class Skill:
    name: str
    description: str
    trigger: str
    parameters: list[SkillParam]
    command: str | None
    returns: str | None
    implementation: str | None
    actions: str | None          # raw ## Actions section text
    source_file: Path


_PARAM_RE = re.compile(
    r"^\s*-\s+(\w+)\s+\((required|optional)\)\s*:\s*(.+)$",
    re.IGNORECASE,
)

_FENCE_RE = re.compile(r"```(?:python)?\n(.*?)```", re.DOTALL)


def _section_text(sections: dict[str, str], key: str) -> str:
    return sections.get(key, "").strip()


def _parse_sections(text: str) -> tuple[str, str, dict[str, str]]:
    """Return (name, description, {section_heading: content})."""
    lines = text.splitlines()
    name = ""
    desc_lines: list[str] = []
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    in_header = True  # still before the first ##

    for line in lines:
        if line.startswith("# ") and not name:
            name = line[2:].strip()
            in_header = True
            continue

        if line.startswith("## "):
            if in_header:
                desc_lines = buf
                in_header = False
            elif current is not None:
                sections[current] = "\n".join(buf).strip()
            current = line[3:].strip()
            buf = []
            continue

        buf.append(line)

    if in_header:
        desc_lines = buf
    elif current is not None:
        sections[current] = "\n".join(buf).strip()

    description = "\n".join(desc_lines).strip()
    return name, description, sections


def _parse_params(text: str) -> list[SkillParam]:
    params = []
    for line in text.splitlines():
        m = _PARAM_RE.match(line)
        if m:
            params.append(SkillParam(
                name=m.group(1),
                required=m.group(2).lower() == "required",
                description=m.group(3).strip(),
            ))
    return params


def _extract_inline(text: str) -> str | None:
    """Extract Python source from a fenced code block, or return None."""
    m = _FENCE_RE.search(text)
    return m.group(1) if m else (text.strip() or None)


def parse_skill(path: Path) -> Skill:
    """Parse a single skill `.md` file into a Skill dataclass."""
    text = path.read_text(encoding="utf-8")
    name, description, sections = _parse_sections(text)

    impl_raw = sections.get("Implementation")
    implementation = _extract_inline(impl_raw) if impl_raw is not None else None

    command_raw = _section_text(sections, "Command")
    command = command_raw.splitlines()[0].strip() if command_raw else None

    actions_raw = _section_text(sections, "Actions")

    return Skill(
        name=name or path.stem,
        description=description,
        trigger=_section_text(sections, "Trigger"),
        parameters=_parse_params(_section_text(sections, "Parameters")),
        command=command or None,
        returns=_section_text(sections, "Returns") or None,
        implementation=implementation,
        actions=actions_raw or None,
        source_file=path,
    )


_SKILL_TEMPLATES_DIR = Path(__file__).parent / "skill_templates"


def load_skills(
    directory: Path,
    templates_dir: Path | None = _SKILL_TEMPLATES_DIR,
) -> list[Skill]:
    """Load skills from *directory*, falling back to *templates_dir* for any missing skill.

    Agent-local files shadow templates: if both define a skill with the same stem,
    the agent-local version wins. This allows agents to override default behaviours.
    """
    templates: dict[str, Skill] = {}
    if templates_dir and templates_dir.is_dir():
        for p in sorted(templates_dir.glob("*.md")):
            templates[p.stem] = parse_skill(p)

    local: dict[str, Skill] = {}
    if directory and directory.is_dir():
        for p in sorted(directory.glob("*.md")):
            local[p.stem] = parse_skill(p)

    merged = {**templates, **local}
    skills = list(merged.values())
    if directory:
        skills += _load_mcp_skills(directory.parent)
    return skills


def _load_mcp_skills(agent_dir: Path) -> list[Skill]:
    """If agents/<name>/mcp_servers.json exists, ask the MCP gateway for each allowed
    server's current tool catalog and synthesize one Skill per tool. Fails open (empty
    list) on any error — MCP is an optional, additive capability, never a hard dependency
    for ordinary skill loading (same fail-open convention as memory.recall)."""
    cfg_path = agent_dir / "mcp_servers.json"
    if not cfg_path.is_file():
        return []
    try:
        from agent_lib.mcp_skills import skills_for_agent
        return skills_for_agent(cfg_path)
    except Exception:
        logger.warning("MCP skill load failed for %s", agent_dir, exc_info=True)
        return []
