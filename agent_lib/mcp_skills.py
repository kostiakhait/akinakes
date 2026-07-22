# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""MCP tool catalog -> Skill objects, so MCP tools are indistinguishable from
hand-written .md skills to SkillMatcher/SkillExecutor.

Each agent that wants MCP tools lists allowed servers in its own
agents/<name>/mcp_servers.json: {"servers": ["filesystem", ...]}. This module
asks the MCP gateway (agents/mcp_gateway) for the live tool catalog of each
listed server and synthesizes one Skill per tool.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

from agent_lib.skill_loader import Skill, SkillParam

MCP_GATEWAY_URL = os.getenv("MCP_GATEWAY_URL", "http://localhost:8097")

_CACHE: dict[str, tuple[float, list[Skill]]] = {}
_TTL = 60.0  # avoid hitting the gateway on every chat message (load_skills hot-reloads)


def skills_for_agent(cfg_path: Path) -> list[Skill]:
    """Return synthesized Skill objects for every tool of every server listed
    in *cfg_path*. Cached per cfg_path for _TTL seconds."""
    key = str(cfg_path)
    now = time.time()
    cached = _CACHE.get(key)
    if cached and now - cached[0] < _TTL:
        return cached[1]

    servers = json.loads(cfg_path.read_text(encoding="utf-8"))["servers"]
    skills: list[Skill] = []
    for server in servers:
        r = httpx.get(f"{MCP_GATEWAY_URL}/servers/{server}/tools", timeout=5.0)
        r.raise_for_status()
        skills += [_tool_to_skill(server, t, cfg_path) for t in r.json()["tools"]]

    _CACHE[key] = (now, skills)
    return skills


def _tool_to_skill(server: str, tool: dict, cfg_path: Path) -> Skill:
    input_schema = tool.get("inputSchema") or {}
    props = input_schema.get("properties") or {}
    required = set(input_schema.get("required") or [])

    params = [
        SkillParam(
            name=p,
            required=(p in required),
            description=(d.get("description") or "") if isinstance(d, dict) else "",
        )
        for p, d in props.items()
    ]

    description = tool.get("description", "")
    return Skill(
        name=f"mcp.{server}.{tool['name']}",
        description=description,
        trigger=description,
        parameters=params,
        command=None,
        returns=None,
        implementation=None,
        actions=(
            f"Call `mcp.call_tool(server={server!r}, tool={tool['name']!r}, "
            f"params=<params>, agent_uid='<AGENT_UID>')`. "
            f"Reply with the tool's result in a natural, human-readable way."
        ),
        source_file=cfg_path,
    )
