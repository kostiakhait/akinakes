# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""LLM adapter factory.

Select the adapter via the LLM_ADAPTER env var. Ships with one reference
implementation (openai_compat, for any OpenAI-compatible API); add more by
subclassing LLMAdapter and registering the name here.
"""
import os
from typing import Optional

from agent_lib.llm.base import LLMAdapter

_adapter: Optional[LLMAdapter] = None


def get_adapter() -> Optional[LLMAdapter]:
    """Return the singleton adapter, creating it on first call."""
    global _adapter
    if _adapter is None:
        _adapter = _make_adapter()
    return _adapter


def set_adapter(adapter: Optional[LLMAdapter]) -> None:
    """Override the singleton adapter (useful in tests)."""
    global _adapter
    _adapter = adapter


def _make_adapter() -> LLMAdapter:
    name = os.getenv("LLM_ADAPTER", "openai_compat").lower()
    if name == "openai_compat":
        from agent_lib.llm.openai_compat import OpenAICompatibleAdapter
        return OpenAICompatibleAdapter()
    raise ValueError(f"Unknown LLM_ADAPTER: {name!r}")
