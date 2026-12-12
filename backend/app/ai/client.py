"""Thin wrapper over any OpenAI-compatible Chat Completions server.

The provider and model are never hardcoded: they come from LLM_BASE_URL /
LLM_MODEL / LLM_API_KEY. If the server is unreachable or errors, we return
None so callers can fall back to a deterministic, local summary. That keeps the
app fully usable even when no model server is running.
"""
from __future__ import annotations

import logging

from ..config import get_settings

logger = logging.getLogger("erisa.ai")


def complete(system_prompt: str, user_prompt: str) -> str | None:
    settings = get_settings()
    try:
        from openai import OpenAI

        client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "not-needed",
            timeout=settings.llm_timeout_seconds,
            max_retries=0,  # fail fast to the deterministic fallback
        )
        resp = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        content = resp.choices[0].message.content
        return content.strip() if content else None
    except Exception as exc:  # noqa: BLE001 - any failure -> fallback
        logger.warning("LLM call failed, using deterministic fallback: %s", exc)
        return None


def model_name() -> str:
    return get_settings().llm_model
