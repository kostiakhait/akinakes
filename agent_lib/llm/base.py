# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import logging
import time
from abc import ABC, abstractmethod
from typing import Callable

logger = logging.getLogger(__name__)


class LLMAdapter(ABC):
    @abstractmethod
    def complete(self, messages: list[dict], model: str = None) -> str:
        """Send messages array, return text response."""
        pass


def call_with_retry(
    fn: Callable[[], str],
    is_retryable: Callable[[Exception], bool],
    max_attempts: int = 3,
    backoff_s: float = 2.0,
) -> str:
    """Call fn() with linear backoff (backoff_s, 2*backoff_s, ...), retrying only
    exceptions is_retryable(exc) accepts (e.g. transient 5xx / network timeouts —
    a downstream LLM backend returning a bare 5xx can otherwise kill a call
    outright). Any other exception (bad API key, malformed request, ...)
    propagates immediately on the first attempt — retrying it would never help.
    Re-raises the last exception if every attempt is exhausted."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            if not is_retryable(exc):
                raise
            last_exc = exc
            logger.warning("LLM call failed (attempt %d/%d), retrying: %s",
                           attempt + 1, max_attempts, exc)
            if attempt < max_attempts - 1:
                time.sleep(backoff_s * (attempt + 1))
    raise last_exc
