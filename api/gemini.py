"""The single batched model call.

One request carries every checklist item and the whole pasted text, and comes
back with a span and a vague flag per item. It never returns a status.

Retries with backoff on 429 and 503, falls back to the next model if the
configured one is not available, and gives up with a message the interface can
print instead of a stack trace.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
from typing import Any

import httpx

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
FALLBACK_MODELS = ("gemini-3-flash", "gemini-2.5-flash", "gemini-3.6-flash")

RETRY_STATUSES = {429, 500, 502, 503, 504}
BACKOFF_SECONDS = (1.5, 4.0, 9.0)
REQUEST_TIMEOUT = 90.0

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "span": {"type": "STRING", "nullable": True},
                    "vague": {"type": "BOOLEAN"},
                },
                "required": ["id", "vague"],
            },
        }
    },
    "required": ["items"],
}

INSTRUCTIONS = """You extract evidence from a client's message. You do not summarise, rewrite, translate or judge quality.

You are given a fixed checklist of decisions that a project of this type needs, and the client's message exactly as it was pasted.

For every checklist item return three things and nothing else:
- id: the item id, copied from the checklist.
- span: the exact substring of the client's message that bears on this decision, copied character for character, or null if the message does not touch this decision at all.
- vague: true only when the span exists but its wording does not settle the decision (a word that needs defining, like "modern", "quickly", "budget friendly", "3 or 4 pages"); false when the wording is specific enough to build from.

Rules you must follow:
1. span must be copied verbatim from the message, including the client's own spelling, casing and punctuation. Never paraphrase it, never translate it, never tidy it, never join two separate messages into one span.
2. span must be contiguous in the message and no longer than 200 characters.
3. If the message does not mention the decision, return null for span and false for vague. Do not guess, do not infer from another decision, do not fill it from what a project like this usually needs.
4. Never return a status, a score, a summary, a reason or an opinion. The only fields are id, span, vague.
5. Return one object for every item in the checklist, in the checklist's order. Nothing else.
6. The message may be in another language or mix two languages. A span in that language is still a valid span; copy it exactly.
"""


class ModelError(Exception):
    """A failure the interface can print."""

    def __init__(self, message: str, code: str = "model_error", status: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def build_prompt(checklist: dict, source_text: str) -> str:
    lines = []
    for item in checklist["items"]:
        lines.append(f"- id: {item['id']} | section: {item['section']} | decision: {item['decision']}")
    item_list = "\n".join(lines)
    return (
        f"{INSTRUCTIONS}\n"
        f"CHECKLIST ({len(checklist['items'])} items):\n{item_list}\n\n"
        f"CLIENT MESSAGE (between the markers, exactly as pasted):\n"
        f"<<<MESSAGE\n{source_text}\nMESSAGE>>>\n"
    )


def _payload(checklist: dict, source_text: str, with_schema: bool) -> dict:
    config: dict[str, Any] = {
        "temperature": 0.15,
        "maxOutputTokens": 4096,
        "responseMimeType": "application/json",
    }
    if with_schema:
        config["responseSchema"] = RESPONSE_SCHEMA
    return {
        "contents": [{"role": "user", "parts": [{"text": build_prompt(checklist, source_text)}]}],
        "generationConfig": config,
    }


def parse_items(raw_text: str) -> list[dict]:
    """Read the model's JSON, tolerating a code fence and a bare array."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    if not text:
        raise ModelError("The model returned an empty response.", code="empty_response")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelError(
            "The model returned something that is not JSON, so no decision could be read from it.",
            code="bad_json",
        ) from exc
    if isinstance(data, dict):
        items = data.get("items", data.get("results", []))
    elif isinstance(data, list):
        items = data
    else:
        items = []
    if not isinstance(items, list):
        raise ModelError("The model response had no item list.", code="bad_shape")
    return [entry for entry in items if isinstance(entry, dict)]


def _model_candidates() -> list[str]:
    models = [DEFAULT_MODEL]
    for name in FALLBACK_MODELS:
        if name not in models:
            models.append(name)
    return models


async def generate(checklist: dict, source_text: str, api_key: str | None = None) -> dict:
    """One batched call. Returns {items, model, attempts, latency_ms}."""
    key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not key:
        raise ModelError(
            "No Gemini API key is set on the server. Add GEMINI_API_KEY to the environment and restart.",
            code="missing_key",
        )

    started = time.monotonic()
    attempts = 0
    last_error: str | None = None
    with_schema = True

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        for model in _model_candidates():
            url = f"{API_ROOT}/models/{model}:generateContent"
            for attempt in range(len(BACKOFF_SECONDS) + 1):
                attempts += 1
                try:
                    response = await client.post(
                        url,
                        headers={"x-goog-api-key": key, "content-type": "application/json"},
                        json=_payload(checklist, source_text, with_schema),
                    )
                except httpx.HTTPError as exc:
                    last_error = f"Could not reach the Gemini API ({exc.__class__.__name__})."
                    if attempt < len(BACKOFF_SECONDS):
                        await asyncio.sleep(_delay(attempt))
                        continue
                    break

                if response.status_code == 200:
                    data = response.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        blocked = (data.get("promptFeedback") or {}).get("blockReason")
                        raise ModelError(
                            f"The model returned no answer{f' (blocked: {blocked})' if blocked else ''}.",
                            code="no_candidate",
                        )
                    parts = candidates[0].get("content", {}).get("parts", []) or []
                    raw_text = "".join(part.get("text", "") for part in parts)
                    items = parse_items(raw_text)
                    return {
                        "items": items,
                        "model": model,
                        "attempts": attempts,
                        "latency_ms": int((time.monotonic() - started) * 1000),
                    }

                body = _short_body(response)
                last_error = f"The model call failed with HTTP {response.status_code}. {body}".strip()

                if response.status_code == 400 and with_schema:
                    # Some model versions reject the response schema. Retry once
                    # without it, still asking for JSON.
                    with_schema = False
                    continue

                if response.status_code == 404:
                    # Model not available on this key: try the next candidate.
                    break

                if response.status_code in RETRY_STATUSES and attempt < len(BACKOFF_SECONDS):
                    await asyncio.sleep(_delay(attempt))
                    continue

                raise ModelError(
                    last_error,
                    code="rate_limited" if response.status_code == 429 else "model_http_error",
                    status=response.status_code,
                )

    raise ModelError(
        last_error or "The model call did not succeed after retries.",
        code="model_unavailable",
    )


def _delay(attempt: int) -> float:
    base = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
    return base + random.uniform(0, 0.75)


def _short_body(response: httpx.Response) -> str:
    try:
        data = response.json()
        error = data.get("error") or {}
        message = error.get("message") or ""
        if message:
            return message[:300]
    except Exception:  # noqa: BLE001 - body is best effort
        pass
    return (response.text or "")[:300]
