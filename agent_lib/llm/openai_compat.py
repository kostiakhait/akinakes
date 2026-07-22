# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""LLM adapter for OpenAI-compatible APIs (OpenAI, OpenRouter, etc.)."""
import os

from agent_lib.llm.base import LLMAdapter, call_with_retry

LLM_API_URL = os.getenv("LLM_API_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL   = os.getenv("LLM_MODEL",   "openai/gpt-4o-mini")


class OpenAICompatibleAdapter(LLMAdapter):
    def __init__(self, url: str = None, key: str = None, model: str = None):
        self._url   = url   or LLM_API_URL
        self._key   = key   or LLM_API_KEY
        self._model = model or LLM_MODEL
        self._client = None

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI
            import httpx
            self._client = OpenAI(
                api_key=self._key,
                base_url=self._url,
                http_client=httpx.Client(timeout=httpx.Timeout(90.0, connect=10.0)),
            )
        return self._client

    def complete(self, messages: list[dict], model: str = None) -> str:
        if not self._key:
            raise RuntimeError("OpenAICompatibleAdapter: LLM_API_KEY not set")

        import openai

        def _once() -> str:
            resp = self._get_client().chat.completions.create(
                model=model or self._model,
                messages=messages,
                max_tokens=8000,
                temperature=0.3,
            )
            return resp.choices[0].message.content or ""

        def _is_retryable(exc: Exception) -> bool:
            # Transient: connection drop, timeout, rate limit, upstream 5xx.
            # NOT retryable: bad key, malformed request, etc. — retrying can't fix those.
            if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError,
                                openai.RateLimitError, openai.InternalServerError)):
                return True
            if isinstance(exc, openai.APIStatusError):
                return exc.status_code >= 500
            return False

        return call_with_retry(_once, _is_retryable)
