"""Client-side Groq quota guard (RPM / RPD / TPM / TPD)."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RateLimitExceeded(Exception):
    """Raised when a call would exceed configured Groq limits."""

    kind: str
    message: str

    def __str__(self) -> str:  # noqa: D105
        return self.message


def estimate_tokens(text: str) -> int:
    """
    Cheap token estimate for budgeting (≈4 chars/token for English).

    Intentionally slightly high so we stay under real provider counts.
    """
    if not text:
        return 0
    # Words are a better floor for short FAQ strings; chars catch long URLs.
    by_chars = max(1, (len(text) + 3) // 4)
    by_words = max(1, len(text.split()))
    return max(by_chars, by_words)


class TokenBudgetLimiter:
    """
    Sliding-window limiter for requests and tokens.

    Defaults match the project's Groq free-tier style caps:
    30 RPM, 1K RPD, 8K TPM, 200K TPD.
    """

    def __init__(
        self,
        *,
        requests_per_minute: int = 30,
        requests_per_day: int = 1000,
        tokens_per_minute: int = 8000,
        tokens_per_day: int = 200_000,
    ) -> None:
        self.requests_per_minute = requests_per_minute
        self.requests_per_day = requests_per_day
        self.tokens_per_minute = tokens_per_minute
        self.tokens_per_day = tokens_per_day
        self._lock = threading.Lock()
        self._minute_events: deque[tuple[float, int]] = deque()  # (ts, tokens)
        self._day_events: deque[tuple[float, int]] = deque()

    def _prune(self, now: float) -> None:
        minute_cut = now - 60.0
        day_cut = now - 86_400.0
        while self._minute_events and self._minute_events[0][0] < minute_cut:
            self._minute_events.popleft()
        while self._day_events and self._day_events[0][0] < day_cut:
            self._day_events.popleft()

    def _totals(self) -> tuple[int, int, int, int]:
        rpm = len(self._minute_events)
        tpm = sum(t for _, t in self._minute_events)
        rpd = len(self._day_events)
        tpd = sum(t for _, t in self._day_events)
        return rpm, tpm, rpd, tpd

    def check(self, estimated_tokens: int) -> None:
        """Raise RateLimitExceeded if this call would breach a quota."""
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            rpm, tpm, rpd, tpd = self._totals()
            if rpm + 1 > self.requests_per_minute:
                raise RateLimitExceeded(
                    "rpm",
                    f"Groq RPM limit reached ({self.requests_per_minute}/min). Retry shortly.",
                )
            if rpd + 1 > self.requests_per_day:
                raise RateLimitExceeded(
                    "rpd",
                    f"Groq daily request limit reached ({self.requests_per_day}/day).",
                )
            if tpm + estimated_tokens > self.tokens_per_minute:
                raise RateLimitExceeded(
                    "tpm",
                    f"Groq TPM budget exceeded ({self.tokens_per_minute} tokens/min).",
                )
            if tpd + estimated_tokens > self.tokens_per_day:
                raise RateLimitExceeded(
                    "tpd",
                    f"Groq daily token limit reached ({self.tokens_per_day}/day).",
                )

    def record(self, used_tokens: int) -> None:
        """Record a completed LLM call."""
        now = time.monotonic()
        tokens = max(0, int(used_tokens))
        with self._lock:
            self._prune(now)
            self._minute_events.append((now, tokens))
            self._day_events.append((now, tokens))

    def snapshot(self) -> dict[str, int]:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            rpm, tpm, rpd, tpd = self._totals()
        return {
            "requests_last_minute": rpm,
            "tokens_last_minute": tpm,
            "requests_last_day": rpd,
            "tokens_last_day": tpd,
            "rpm_limit": self.requests_per_minute,
            "tpm_limit": self.tokens_per_minute,
            "rpd_limit": self.requests_per_day,
            "tpd_limit": self.tokens_per_day,
        }


_limiter: TokenBudgetLimiter | None = None
_limiter_lock = threading.Lock()


def get_limiter(config: dict[str, Any] | None = None) -> TokenBudgetLimiter:
    """Process-wide limiter (singleton), configured from ``config['llm_limits']``."""
    global _limiter
    with _limiter_lock:
        if _limiter is None:
            limits = (config or {}).get("llm_limits") or {}
            _limiter = TokenBudgetLimiter(
                requests_per_minute=int(limits.get("requests_per_minute", 30)),
                requests_per_day=int(limits.get("requests_per_day", 1000)),
                tokens_per_minute=int(limits.get("tokens_per_minute", 8000)),
                tokens_per_day=int(limits.get("tokens_per_day", 200_000)),
            )
        return _limiter


def reset_limiter_for_tests() -> None:
    global _limiter
    with _limiter_lock:
        _limiter = None
