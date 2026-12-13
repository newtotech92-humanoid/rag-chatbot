"""LLM (or extractive) generation grounded on retrieved chunks."""

from __future__ import annotations

import logging
import re
from typing import Any, Sequence

from src.config import load_config
from src.generation.prompts import SYSTEM_PROMPT, build_user_prompt
from src.generation.rate_limit import (
    RateLimitExceeded,
    estimate_tokens,
    get_limiter,
)
from src.retrieval.retriever import ScoredChunk

logger = logging.getLogger(__name__)


def format_context(chunks: Sequence[ScoredChunk]) -> str:
    """
    Compact context for low token use.

    Omits chunk ids / scores; keeps attr + scheme + fact text only.
    """
    blocks: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        meta = chunk.metadata
        attr = meta.get("attr") or "fact"
        scheme = meta.get("scheme_name") or meta.get("scheme_id") or ""
        # Strip "Source page: …" — citation is attached by the formatter
        text = re.sub(
            r"\s*Source page:\s*\S+\.?\s*$",
            "",
            (chunk.text or "").strip(),
            flags=re.I,
        )
        label = f"{scheme} | {attr}" if scheme else str(attr)
        blocks.append(f"[{i}] {label}\n{text}")
    return "\n\n".join(blocks)


def select_context_chunks(
    chunks: Sequence[ScoredChunk],
    *,
    max_chunks: int = 2,
) -> list[ScoredChunk]:
    """
    Prefer the fewest chunks that still ground the answer.

    If the top hit already matches a concrete attr (not overview/process),
    send only that chunk to stay under Groq TPM.
    """
    if not chunks:
        return []
    max_chunks = max(1, int(max_chunks))
    top = chunks[0]
    attr = str(top.metadata.get("attr") or "")
    if attr and attr not in {"overview", "process"} and max_chunks >= 1:
        return [top]
    return list(chunks[:max_chunks])


def _extractive_answer(chunks: Sequence[ScoredChunk]) -> str:
    """
    Offline / rate-limit fallback when LLM is unavailable.

    Uses the top chunk text, strips trailing source-page sentences, caps length.
    """
    text = chunks[0].text.strip()
    text = re.sub(r"\s*Source page:\s*\S+\.?\s*$", "", text, flags=re.I)
    sentences = _split_sentences(text)
    return " ".join(sentences[:3]).strip()


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


class Generator:
    """OpenAI-compatible chat completion wrapper with extractive fallback."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or load_config()
        env = self.config["env"]
        gen = self.config.get("generation") or {}
        self.provider = env.get("llm_provider", "openai")
        self.api_key = env.get("llm_api_key", "") or ""
        self.model = env.get("llm_model", "gpt-4o-mini")
        self.base_url = env.get("llm_base_url", "") or None
        self.temperature = float(gen.get("temperature", 0.1))
        # Reasoning models (gpt-oss) need headroom beyond the visible 3 sentences
        self.max_tokens = int(gen.get("max_tokens", 512))
        self.context_chunks = int(gen.get("context_chunks", 2))
        self.limiter = get_limiter(self.config)

    @property
    def llm_available(self) -> bool:
        if self.provider == "ollama":
            return True
        return bool(self.api_key)

    def generate(self, question: str, chunks: Sequence[ScoredChunk]) -> str:
        if not chunks:
            raise ValueError("Cannot generate without retrieved chunks")

        slim = select_context_chunks(chunks, max_chunks=self.context_chunks)

        if not self.llm_available:
            logger.info("No LLM API key — using extractive answer from top chunk")
            return _extractive_answer(slim)

        # Atomic attribute facts are already one complete sentence in the chunk.
        # Prefer extractive here: gpt-oss often burns max_tokens on reasoning and
        # truncates the visible answer (e.g. "The latest NAV of the HDFC Silver ETF").
        top_attr = str(slim[0].metadata.get("attr") or "")
        if top_attr and top_attr not in {"overview", "process"}:
            logger.info("Extractive answer for attr=%s (skip LLM)", top_attr)
            return _extractive_answer(slim)

        context = format_context(slim)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_user_prompt(context=context, question=question),
            },
        ]
        prompt_tokens = sum(estimate_tokens(m["content"]) for m in messages)
        # Budget prompt + reserved completion against TPM/TPD before calling
        estimated_total = prompt_tokens + self.max_tokens

        try:
            self.limiter.check(estimated_total)
        except RateLimitExceeded as exc:
            logger.warning("LLM rate limit — extractive fallback (%s)", exc.kind)
            return _extractive_answer(slim)

        logger.debug(
            "LLM call model=%s prompt_tokens≈%s max_tokens=%s chunks=%s",
            self.model,
            prompt_tokens,
            self.max_tokens,
            len(slim),
        )
        text, used, finish_reason = self._chat(messages)
        self.limiter.record(used if used > 0 else estimated_total)

        if _looks_truncated(text, finish_reason):
            logger.warning(
                "LLM answer truncated (finish_reason=%s) — extractive fallback",
                finish_reason,
            )
            return _extractive_answer(slim)
        return text

    def _chat(self, messages: list[dict[str, str]]) -> tuple[str, int, str]:
        from openai import OpenAI

        kwargs: dict[str, Any] = {"api_key": self.api_key or "ollama"}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        elif self.provider == "groq":
            kwargs["base_url"] = "https://api.groq.com/openai/v1"
        elif self.provider == "ollama":
            kwargs["base_url"] = "http://localhost:11434/v1"
            kwargs["api_key"] = self.api_key or "ollama"

        client = OpenAI(**kwargs)
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        choice = response.choices[0]
        content = (choice.message.content or "").strip()
        finish_reason = str(getattr(choice, "finish_reason", "") or "")
        used = 0
        usage = getattr(response, "usage", None)
        if usage is not None:
            used = int(getattr(usage, "total_tokens", 0) or 0)
        return content, used, finish_reason


def _looks_truncated(text: str, finish_reason: str) -> bool:
    """True when the model hit the token cap or the answer ends mid-phrase."""
    if finish_reason == "length":
        return True
    cleaned = (text or "").strip()
    if not cleaned:
        return True
    # Incomplete visible answer (e.g. "The latest NAV of the HDFC Silver ETF")
    if cleaned[-1] not in ".!?\"'”’":
        return True
    return False
