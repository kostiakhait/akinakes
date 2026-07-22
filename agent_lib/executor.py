# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""SkillExecutor — dispatches skill.execute requests to Python implementations.

Execution priority:
  1. function_table entry (explicit code-level override, e.g. standard skills)
  2. ## Actions section (LLM generates JSON plan → action API calls)
  3. ## Implementation inline code
  4. error

Skills are reloaded from disk on every call (hot-reload without restart).
"""
from __future__ import annotations

import builtins
import inspect
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from agent_lib.skill_loader import load_skills

logger = logging.getLogger(__name__)

# ── Safe builtins for inline exec scope ──────────────────────────────────────

_SAFE_BUILTIN_NAMES = [
    "None", "True", "False",
    "bool", "int", "float", "str", "bytes", "bytearray",
    "list", "dict", "set", "frozenset", "tuple",
    "len", "range", "enumerate", "zip", "map", "filter",
    "sorted", "reversed", "min", "max", "sum", "abs", "round",
    "all", "any", "next", "iter",
    "isinstance", "issubclass", "hasattr", "getattr", "setattr",
    "repr", "format", "print",
    "Exception", "ValueError", "TypeError", "KeyError",
    "RuntimeError", "StopIteration",
]

_SAFE_BUILTINS: dict = {
    name: getattr(builtins, name)
    for name in _SAFE_BUILTIN_NAMES
    if hasattr(builtins, name)
}


# ── Public dataclasses ────────────────────────────────────────────────────────

@dataclass
class ExecutionContext:
    room_id: str
    sender_uid: str
    request_uid: str
    reply_fn: Callable[[str], None]
    publish_fn: Callable[[dict], None]
    http: Any = None
    agent_uid: str = ""
    attachments: list = field(default_factory=list)
    request_text: str = ""


@dataclass
class SkillResult:
    ok: bool
    value: Any = None
    error: str | None = None

    @classmethod
    def success(cls, value: Any = None) -> "SkillResult":
        return cls(ok=True, value=value)

    @classmethod
    def failure(cls, error: str) -> "SkillResult":
        return cls(ok=False, error=error)


# ── Action API registry ───────────────────────────────────────────────────────

_BUILTIN_ACTIONS_DIR = Path(__file__).parent / "actions"
_USER_PLUGINS_DIR     = _BUILTIN_ACTIONS_DIR / "plugins"


def _build_api_catalog() -> dict[str, Callable]:
    """Return a flat map of 'module.function' → callable for all action modules.

    Built-in modules (agent_lib/actions/*.py) and user plugins
    (agent_lib/actions/plugins/*.py) are both auto-discovered via the same
    loader — adding a new built-in module requires no change here.
    """
    from agent_lib.actions.plugins import load_plugins, get_all_actions
    load_plugins(_BUILTIN_ACTIONS_DIR)
    load_plugins(_USER_PLUGINS_DIR)
    return get_all_actions()


def _api_signatures(catalog: dict[str, Callable]) -> str:
    """Return a compact textual description of available action functions for the LLM."""
    lines = []
    for dotted, fn in sorted(catalog.items()):
        try:
            sig = inspect.signature(fn)
            params = []
            for p in sig.parameters.values():
                if p.default is inspect.Parameter.empty:
                    params.append(p.name)
                else:
                    params.append(f"{p.name}={p.default!r}")
            line = f"- {dotted}({', '.join(params)})"
            doc = (fn.__doc__ or "").strip().splitlines()[0]
            if doc:
                line += f"  # {doc}"
            lines.append(line)
        except Exception:
            lines.append(f"- {dotted}(...)")
    return "\n".join(lines)


# ── LLM Action Planner ────────────────────────────────────────────────────────

_PLAN_SYSTEM = """\
You are an action planner for an AI agent. Given:
- The skill's Actions specification
- Available API functions
- The user's request (and chat history)

Output EXACTLY ONE JSON object — no markdown, no explanation, just raw JSON.

Choose one of these formats:

1. Execute an action:
   {{"action": "module.function", "params": {{"param1": "value1", "param2": "value2"}}}}

2. Ask the user for missing info:
   {{"action": "ask_user", "message": "What should the ... be called?"}}

3. Report an error (use only if the action is impossible):
   {{"action": "error", "message": "Explanation in the user's language"}}

Rules:
- caller_email is ALWAYS provided by the system from ctx.sender_uid — NEVER include it in params
- Use the exact dotted name from the API list
- Output ONLY the JSON object, nothing else
"""


def _run_llm_plan(
    actions_spec: str,
    api_catalog: dict[str, Callable],
    text: str,
    history: str,
    sender_uid: str,
    attachments_context: str = "",
) -> dict | None:
    """Ask LLM to generate a JSON action plan. Returns parsed dict or None on failure."""
    from agent_lib.llm import get_adapter

    sigs = _api_signatures(api_catalog)
    history_block = f"\nCHAT HISTORY:\n{history}\n" if history else ""
    att_block     = f"\n{attachments_context}\n"     if attachments_context else ""
    user_msg = f"User request: {text}{att_block}{history_block}\n\nActions spec:\n{actions_spec}\n\nAvailable API:\n{sigs}"

    adapter = get_adapter()
    for attempt in range(3):
        try:
            raw = adapter.complete([
                {"role": "system",  "content": _PLAN_SYSTEM},
                {"role": "user",    "content": user_msg},
            ])
            raw = raw.strip()
            # Strip markdown fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            plan = json.loads(raw)
            if "action" in plan:
                return plan
            logger.warning("LLM plan missing 'action' key (attempt %d): %s", attempt + 1, raw)
        except json.JSONDecodeError:
            logger.warning("LLM returned invalid JSON (attempt %d): %s", attempt + 1, raw[:200])
        except Exception as exc:
            logger.error("LLM plan error (attempt %d): %s", attempt + 1, exc)
            break
    return None


# ── Executor ──────────────────────────────────────────────────────────────────

class SkillExecutor:
    """Executes a named skill using function table/Actions/Implementation (in priority order)."""

    def __init__(
        self,
        skills_dir: Path,
        function_table: dict[str, Callable] | None = None,
    ) -> None:
        self._skills_dir = skills_dir
        self._function_table: dict[str, Callable] = function_table or {}

    def execute(
        self,
        skill_name: str,
        params: dict,
        ctx: ExecutionContext,
    ) -> SkillResult:
        all_skills = {s.name: s for s in load_skills(self._skills_dir)}
        skill = all_skills.get(skill_name)

        # Priority 1: function table (standard skills, backward compat)
        fn = self._function_table.get(skill_name)
        if fn:
            return self._run_fn(fn, params, ctx)

        # Priority 2: LLM-based ## Actions section
        if skill and skill.actions:
            return self._run_actions(skill.actions, params, ctx)

        # Priority 3: ## Implementation inline code
        if skill and skill.implementation:
            return self._run_inline(skill.implementation, params, ctx)

        return SkillResult.failure(
            f"No implementation for skill {skill_name!r} "
            f"(not in function table, no ## Actions, no ## Implementation)"
        )

    # ── Private helpers ───────────────────────────────────────────────────────

    def _run_actions(
        self,
        actions_spec: str,
        params: dict,
        ctx: ExecutionContext,
    ) -> SkillResult:
        from agent_lib.actions import PermissionDenied
        from agent_lib.llm import get_adapter

        text    = params.get("_text", "")
        history = params.get("_history", "")
        catalog = _build_api_catalog()

        # Substitute runtime context variables into the spec
        resolved_spec = (actions_spec
            .replace("<AGENT_UID>", ctx.agent_uid or "")
            .replace("<ROOM_ID>",   ctx.room_id or ""))

        att_ctx = params.get("_attachments_context", "")
        plan = _run_llm_plan(resolved_spec, catalog, text, history, ctx.sender_uid,
                             attachments_context=att_ctx)
        if plan is None:
            ctx.reply_fn("I'm having trouble understanding what to do. Could you rephrase your request?")
            return SkillResult.failure("LLM planner returned no valid plan after retries")

        action = plan.get("action", "")

        if action == "ask_user":
            ctx.reply_fn(plan.get("message", "Could you clarify your request?"))
            return SkillResult.success()

        if action == "error":
            ctx.reply_fn(plan.get("message", "I cannot complete that request."))
            return SkillResult.failure(plan.get("message", ""))

        fn = catalog.get(action)
        if fn is None:
            ctx.reply_fn("I'm sorry, I couldn't find the right tool to handle that request.")
            return SkillResult.failure(f"Unknown action: {action!r}")

        call_params: dict = plan.get("params", {}) or {}
        logger.info("executor: action=%s caller_email=%r (from ctx.sender_uid)", action, ctx.sender_uid)
        call_params["caller_email"] = ctx.sender_uid

        try:
            result = fn(**call_params)
            # Format result for the user
            reply = _format_action_result(action, result, call_params)
            ctx.reply_fn(reply)
            return SkillResult.success(result)
        except PermissionDenied as exc:
            # Ask LLM to rephrase the error in the user's language
            try:
                adapter = get_adapter()
                reply = adapter.complete([
                    {"role": "system", "content":
                        "You are a helpful assistant. Rephrase the following permission error "
                        "in a polite, friendly way in the same language the user used. "
                        "Do NOT mention technical details like UIDs or API names."},
                    {"role": "user", "content":
                        f"User request: {text}\nError: {exc.message}"},
                ])
            except Exception:
                reply = "I'm sorry, you don't have permission to do that."
            ctx.reply_fn(reply)
            return SkillResult.failure(str(exc))
        except ValueError as exc:
            ctx.reply_fn(str(exc))
            return SkillResult.failure(str(exc))
        except Exception as exc:
            logger.error("action %r raised: %s", action, exc, exc_info=True)
            ctx.reply_fn("Something went wrong while executing your request. Please try again.")
            return SkillResult.failure(str(exc))

    def _run_fn(
        self,
        fn: Callable,
        params: dict,
        ctx: ExecutionContext,
    ) -> SkillResult:
        try:
            value = fn(params, ctx)
            return SkillResult.success(value)
        except Exception as exc:
            logger.error("skill fn raised: %s", exc, exc_info=True)
            return SkillResult.failure(str(exc))

    def _run_inline(
        self,
        code: str,
        params: dict,
        ctx: ExecutionContext,
    ) -> SkillResult:
        scope: dict = {
            "__builtins__": _SAFE_BUILTINS,
            "params":  params,
            "reply":   ctx.reply_fn,
            "publish": ctx.publish_fn,
            "http":    ctx.http,
            "result":  None,
        }
        try:
            exec(code, scope)  # noqa: S102
            return SkillResult.success(scope.get("result"))
        except Exception as exc:
            logger.error("skill inline raised: %s", exc, exc_info=True)
            return SkillResult.failure(str(exc))


def _format_action_result(action: str, result: Any, params: dict | None = None) -> str:
    """Convert an action result to a human-readable reply."""
    if result is None:
        verb = action.split(".")[-1].replace("_", " ")
        name = None
        if params:
            name = params.get("name_or_id") or params.get("name") or params.get("title")
            if name and name == params.get("caller_email"):
                name = None
        if name:
            return f"Done — {verb} **{name}**."
        return f"Done — {verb} completed."

    if isinstance(result, list):
        if not result:
            return "No items found."
        if isinstance(result[0], dict):
            names = [
                r.get("display_name") or r.get("name") or r.get("title") or r.get("uid") or str(r)
                for r in result
            ]
            return "\n".join(f"• {n}" for n in names)
        return "\n".join(f"• {item}" for item in result)

    if isinstance(result, dict):
        # Never expose raw binary payloads (e.g. image generation results)
        if "base64" in result or "data" in result:
            return "Done."
        name = result.get("name") or result.get("uid") or result.get("title")
        rid  = result.get("id") or result.get("uid", "")
        verb = action.split(".")[-1]
        if verb.startswith("create"):
            return f"Created **{name}**." + (f" (id: {rid[:8]}...)" if rid and len(rid) > 8 else "")
        if verb.startswith("rename"):
            return f"Renamed to **{name}**."
        if verb.startswith("delete"):
            return "Deleted successfully."
        return f"**{name}**" if name else "Done."

    return str(result)
