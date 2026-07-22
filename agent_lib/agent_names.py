# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""UID -> human display-name and gender registry.

agent_names.json  — uid: display_name
agent_genders.json — uid: "m" | "f"

Both files are single sources of truth; agentBuilder appends entries on creation.
"""
import json
from pathlib import Path
from typing import Dict

_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "config" / "agent_names.json"
_GENDERS_PATH  = Path(__file__).resolve().parent.parent / "config" / "agent_genders.json"


def _load() -> Dict[str, str]:
    try:
        return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _load_genders() -> Dict[str, str]:
    try:
        return json.loads(_GENDERS_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def display_name_for(uid: str) -> str:
    """Return the agent's human display name, or the uid itself if unregistered."""
    return _load().get(uid, uid)


def gender_for(uid: str) -> str:
    """Return 'm' or 'f' for the agent. Defaults to 'm' if unregistered."""
    return _load_genders().get(uid, "m")


def gender_hint(uid: str) -> str:
    """Return a brief Russian-aware gender instruction for LLM system prompts."""
    g = gender_for(uid)
    if g == "f":
        return (
            "You are female. When speaking Russian about yourself, use feminine verb forms "
            "(e.g. «я готова», «я рада», «я была», «я сделала»)."
        )
    return (
        "You are male. When speaking Russian about yourself, use masculine verb forms "
        "(e.g. «я готов», «я рад», «я был», «я сделал»)."
    )


def register_agent_name(uid: str, display_name: str) -> None:
    """Add or update a uid -> display_name entry in the registry file."""
    names = _load()
    names[uid] = display_name
    _REGISTRY_PATH.write_text(json.dumps(names, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
