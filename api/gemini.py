"""The single batched model call.

One request carries every checklist item and the whole pasted text, and comes
back with a span and a vague flag per item. It never returns a status.

Retries with backoff on 429 and 503, falls back to the next model if the
configured one is not available, and gives up with a message the interface can
print instead of a stack trace.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import random
import time
from typing import Any

import httpx

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash")
MODEL_TEMPERATURE = float(os.environ.get("GEMINI_TEMPERATURE", "0.15"))

GROQ_API_ROOT = "https://api.groq.com/openai/v1"
GROQ_FALLBACK_MODELS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b")

RETRY_STATUSES = {429, 500, 502, 503, 504}
# Switch fast when a model is slow or overloaded: 6 seconds per model attempt, 50s total.
BACKOFF_SECONDS = (1.0, 2.5)
REQUEST_TIMEOUT = 6.0
TOTAL_DEADLINE = 50.0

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
                    "relevant": {"type": "BOOLEAN"},
                },
                "required": ["id", "vague", "relevant"],
            },
        }
    },
    "required": ["items"],
}

INSTRUCTIONS = """You extract evidence from a client's message. You do not summarise, rewrite, translate or judge quality.

You are given a fixed checklist of decisions that a project of this type needs, and the client's message exactly as it was pasted.

For every checklist item return four things and nothing else:
- id: the item id, copied from the checklist.
- span: the exact substring of the client's message that bears on this decision, copied character for character, or null only when the message is completely silent on it.
- vague: true only when the span exists but its own wording leaves the answer open; false when the span states something specific enough to build from.
- relevant: true when a builder would have to get this decision settled before starting this particular job, whatever the answer turns out to be.

Rules you must follow:
1. span must be copied verbatim from the message, including the client's own spelling, casing and punctuation. Never paraphrase it, never translate it, never tidy it, never join two separate messages into one span.
2. span must be contiguous in the message and no longer than 200 characters.
3. A partial answer is still an answer. If the message says anything at all that bears on the decision - a wish, a rough number, a list that names only some of the pages, a sentence that half settles it - return that text as the span and set vague to true. Return null only when the message says nothing whatever about the decision.
4. Never return null because the checklist question asks a yes/no question or offers two options. If the message picks an option, rules one out, or answers the question in part, that is a span.
5. Take the smallest span that carries the answer, but never cut it short. If the answer is a list, include the whole list. If it is a number, include the number and its unit ("3 weeks", "50,000"). If it is a date, include the date.
6. vague is about the wording, never about politeness. A sentence that names a concrete thing, a list, a number or an action is not vague however politely it is put: "it would be great if you can add a blog section" is a request for a blog section, so vague is false. vague is true for a judgement with nothing named ("modern", "clean and professional"), an estimate ("around 50,000"), a choice left open ("3 or 4 pages"), or a value attached to a condition ("within 3 weeks if possible").
7. If the message does not mention the decision, return null for span and false for vague. Do not guess, do not infer from another decision, do not fill it from what a project like this usually needs.
8. Never return a status, a score, a summary, a reason or an opinion. The only fields are id, span, vague, relevant.
9. Return one object for every item in the checklist, in the checklist's order. Nothing else.
10. The message may be in another language or mix two languages. A span in that language is still a valid span; copy it exactly.
11. Mark at most seven items relevant, and never mark an item relevant only because it is important in general.
- If an item asks what the system should do, and the message only describes what a person does by hand today, return span null. The manual step is the problem being described, not the answer.
- If an item asks for specific attributes, fields, or details of a thing, and the message only names the document or thing itself (for example, "supplier invoices" for which fields the output needs), return span null. Naming the object does not name its fields.
- When the message names concrete reference sites, products, or examples (such as two reference websites for visual direction), include those names in span and set vague to false.

Worked example, so the difference between a span and a null is not a matter of taste:

CLIENT MESSAGE: "Need a site for my bakery. A few key pages like Home, About and Contact, and we want it live in about 3 weeks."
- A3 (which pages exist) -> span "A few key pages like Home, About and Contact", vague false. The pages are named, so the list is settled even though "a few" is loose.
- C8 (what date it must be live) -> span "in about 3 weeks", vague true. It is an estimate, and it names no date.
- D11 (budget range) -> span null, vague false. The message says nothing about money.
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


def _payload(
    checklist: dict,
    source_text: str,
    with_schema: bool,
    with_thinking: bool = True,
    temperature: float = MODEL_TEMPERATURE,
) -> dict:
    config: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": 4096,
        "responseMimeType": "application/json",
    }
    if with_thinking:
        # The 3.x models think before they answer, and on a 20 item extraction
        # that thinking is most of the wait. Low is plenty for copying spans.
        config["thinkingConfig"] = {"thinkingLevel": "LOW"}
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


def _groq_candidates() -> list[str]:
    configured = os.environ.get("GROQ_MODEL", "").strip()
    models = [configured] if configured else []
    for name in GROQ_FALLBACK_MODELS:
        if name not in models:
            models.append(name)
    return models


async def generate(
    checklist: dict,
    source_text: str,
    api_key: str | None = None,
    temperature: float | None = None,
    model_override: str | None = None,
) -> dict:
    """One batched call. Falls back across fast Gemini models, then Groq.

    Returns {items, raw_items, model, temperature, attempts, latency_ms}.
    """
    key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    temp = MODEL_TEMPERATURE if temperature is None else float(temperature)
    if not key and not groq_key:
        raise ModelError(
            "No Gemini API key is set on the server. Add GEMINI_API_KEY to the environment and restart.",
            code="missing_key",
        )

    started = time.monotonic()
    attempts = 0
    last_error: str | None = None
    candidates_list = (
        (model_override.strip(),)
        if model_override and model_override.strip()
        else _model_candidates()
    )

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        if key:
            gemini_auth_failed = False
            for model in candidates_list:
                if gemini_auth_failed:
                    break
                url = f"{API_ROOT}/models/{model}:generateContent"
                with_schema = True
                with_thinking = True
                # Retry only on 400 flag downgrades (thinkingConfig / schema);
                # on timeout, 404, 429, or 5xx switch straight to the next model.
                for _ in range(3):
                    if time.monotonic() - started > TOTAL_DEADLINE:
                        raise ModelError(
                            "The model call ran past its time budget, so no decision could be read. "
                            "Try again, or trim the paste.",
                            code="model_timeout",
                        )
                    attempts += 1
                    try:
                        response = await client.post(
                            url,
                            headers={"x-goog-api-key": key, "content-type": "application/json"},
                            json=_payload(checklist, source_text, with_schema, with_thinking, temperature=temp),
                        )
                    except httpx.HTTPError as exc:
                        last_error = f"Could not reach Gemini ({model}: {exc.__class__.__name__})."
                        break

                    if response.status_code == 200:
                        data = response.json()
                        candidates = data.get("candidates") or []
                        if not candidates:
                            blocked = (data.get("promptFeedback") or {}).get("blockReason")
                            last_error = (
                                f"The model returned no answer{f' (blocked: {blocked})' if blocked else ''}."
                            )
                            break
                        parts = candidates[0].get("content", {}).get("parts", []) or []
                        raw_text = "".join(part.get("text", "") for part in parts)
                        try:
                            items = parse_items(raw_text)
                        except ModelError as exc:
                            last_error = exc.message
                            break
                        return {
                            "items": items,
                            "raw_items": items,
                            "model": model,
                            "temperature": temp,
                            "attempts": attempts,
                            "latency_ms": int((time.monotonic() - started) * 1000),
                        }

                    body = _short_body(response)
                    last_error = f"The model call failed with HTTP {response.status_code}. {body}".strip()

                    if response.status_code in (401, 403) or (
                        response.status_code == 400 and "api key" in body.lower()
                    ):
                        # Auth failed for this Gemini key; skip remaining Gemini
                        # models and jump straight to Groq fallback.
                        gemini_auth_failed = True
                        break

                    if response.status_code == 400 and with_thinking:
                        with_thinking = False
                        continue

                    if response.status_code == 400 and with_schema:
                        with_schema = False
                        continue

                    if response.status_code == 404 or response.status_code in RETRY_STATUSES:
                        break

                    raise ModelError(
                        last_error,
                        code="rate_limited" if response.status_code == 429 else "model_http_error",
                        status=response.status_code,
                    )

        if groq_key:
            prompt = (
                build_prompt(checklist, source_text)
                + '\nReturn ONLY a JSON object of the form {"items": [{"id": "...", "span": "..." or null, "vague": true/false, "relevant": true/false}]}.'
            )
            for model in _groq_candidates():
                if time.monotonic() - started > TOTAL_DEADLINE:
                    raise ModelError(
                        "The model call ran past its time budget, so no decision could be read. "
                        "Try again, or trim the paste.",
                        code="model_timeout",
                    )
                attempts += 1
                try:
                    response = await client.post(
                        f"{GROQ_API_ROOT}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {groq_key}",
                            "content-type": "application/json",
                        },
                        json={
                            "model": model,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": temp,
                            "max_tokens": 4096,
                            "response_format": {"type": "json_object"},
                        },
                    )
                except httpx.HTTPError as exc:
                    last_error = f"Could not reach Groq ({model}: {exc.__class__.__name__})."
                    continue

                if response.status_code == 200:
                    data = response.json()
                    choices = data.get("choices") or []
                    raw_text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
                    try:
                        items = parse_items(raw_text)
                    except ModelError as exc:
                        last_error = exc.message
                        continue
                    return {
                        "items": items,
                        "raw_items": items,
                        "model": f"groq/{model}",
                        "temperature": temp,
                        "attempts": attempts,
                        "latency_ms": int((time.monotonic() - started) * 1000),
                    }

                body = _short_body(response)
                last_error = f"The Groq fallback call failed with HTTP {response.status_code}. {body}".strip()
                if response.status_code == 404 or response.status_code in RETRY_STATUSES:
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


# --------------------------------------------------------------------------
# which kind of work is this
# --------------------------------------------------------------------------
# The paste screen used to ask the person to pick a kind of work from a tray of
# eighteen. That is one decision too many on a first visit, so the model reads
# the message and names the kind. It is a best-effort answer by design: this
# function never raises, and the screen falls back to its own word matching and
# then to asking, so a classification failure can cost a click but never a run.

CLASSIFY_INSTRUCTIONS = (
    "You are choosing which kind of work a client request is, so the right checklist is used.\n"
    "Judge by the work being asked for, not by the client's industry: a bakery that wants a logo is "
    "branding, a bakery that wants a five page site is a website.\n"
    "An app that ships to the App Store or Play Store is a mobile app even when it also needs an admin "
    "panel or a dashboard behind it.\n"
    "A site on a platform the client already has (WordPress, Shopify, Wix, Squarespace) is a website, "
    "and a login on its own does not make something a web app.\n"
    "A website presents a business, its content or its products: brochure sites, shops, landing pages. A "
    "web app is a tool with accounts that people use to get something done: dashboards, portals, "
    "marketplaces, member areas, internal systems.\n"
    "The kind is the main deliverable, so weigh the whole brief rather than the words that appear in it. A "
    "site that is mostly pages and content, with one login, one booking page, a password-protected gallery "
    "or an admin screen as a part of it, is a website. A brief that is mostly accounts, tools and screens "
    "people work in is a web app.\n"
    "If the message asks for more than one thing, choose the kind that is most of the work.\n"
    "Answer with exactly one id from the list, in lowercase, and nothing else. "
    "If the message is not clearly work of one of these kinds, answer none."
)


def build_classify_prompt(kinds: list[dict], source_text: str) -> str:
    """Each kind is described by what it is and what it asks the client, because
    those decisions are what separates a video edit from a motion-graphics job."""
    lines = []
    for kind in kinds:
        label = kind.get("label") or kind["id"]
        description = (kind.get("description") or "").strip()
        line = f"- {kind['id']}: {label}. {description}".rstrip()
        decisions = [str(entry).strip() for entry in (kind.get("decisions") or []) if str(entry).strip()]
        if decisions:
            line += "\n    asks: " + " | ".join(decisions)
        lines.append(line)
    return (
        f"{CLASSIFY_INSTRUCTIONS}\n\nKINDS OF WORK:\n" + "\n".join(lines)
        + "\n\nCLIENT MESSAGE (between the markers, exactly as pasted):\n"
        + f"<<<MESSAGE\n{source_text}\nMESSAGE>>>\n"
    )


def parse_kind(raw_text: str, kinds: list[dict]) -> str | None:
    """The first word of the answer that is one of the kinds, or None."""
    wanted = {kind["id"] for kind in kinds}
    for token in (raw_text or "").lower().replace("\n", " ").replace(".", " ").split():
        token = token.strip("`\"'*:,;")
        if token in wanted:
            return token
    return None


async def classify_kind(source_text: str, kinds: list[dict], api_key: str | None = None) -> dict:
    """Best effort, never raises: {"kind", "model", "latency_ms"}."""
    started = time.monotonic()
    result = {"kind": None, "model": None, "latency_ms": 0, "note": ""}
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if not kinds:
        result["note"] = "no checklists"
        return result
    if not key:
        result["note"] = "no Gemini key on the server"
        return result
    prompt = build_classify_prompt(kinds, source_text)
    # Two payload shapes for the same question: a model that does not know the
    # thinking flag answers the plain one, so a retired config costs one 400
    # rather than the whole feature.
    payloads = [
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 128,
                "thinkingConfig": {"thinkingLevel": "LOW"},
            },
        },
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 128},
        },
    ]
    # A classification is one short answer, but it runs on the same free model
    # as a full extraction, so it gets more than the request timeout: a long
    # brief once came back as "no answer" at ten seconds.
    async with httpx.AsyncClient(timeout=max(REQUEST_TIMEOUT, 20.0)) as client:
        for model in _model_candidates():
            response = None
            for payload in payloads:
                try:
                    response = await client.post(
                        f"{API_ROOT}/models/{model}:generateContent",
                        headers={"x-goog-api-key": key, "content-type": "application/json"},
                        json=payload,
                    )
                except httpx.HTTPError:
                    response = None
                    break
                if response.status_code != 400:
                    break
            if response is None:
                result["note"] = f"{model}: no answer"
                continue
            if response.status_code != 200:
                result["note"] = f"{model}: HTTP {response.status_code} {_short_body(response)[:120]}".strip()
                if response.status_code in (401, 403):
                    break
                continue
            data = response.json()
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content", {}).get("parts", []) if candidates else []) or []
            raw = "".join(part.get("text", "") for part in parts)
            kind = parse_kind(raw, kinds)
            result = {"kind": kind, "model": model,
                      "latency_ms": int((time.monotonic() - started) * 1000),
                      "note": "" if kind else f"{model}: answered {raw.strip()[:60]!r}"}
            if kind:
                return result
    return result


# --------------------------------------------------------------------------
# screenshot paste: verbatim OCR via Gemini multimodal vision
# --------------------------------------------------------------------------
VISION_INSTRUCTIONS = (
    "Transcribe the client's project message from this screenshot verbatim, keeping the exact "
    "spelling, casing, numbers, punctuation, and line breaks. Strip only app chrome (timestamps, "
    "battery bars, nav buttons). Do not summarize, translate, or invent text. "
    "If the image is unreadable or contains no message text, return an empty string and nothing else."
)


async def extract_text_from_image(
    image_bytes: bytes,
    mime_type: str,
    api_key: str | None = None,
) -> dict:
    """Best effort verbatim OCR using Gemini vision. Never raises; falls back to empty text."""
    started = time.monotonic()
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return {
            "text": "",
            "readable": False,
            "model": None,
            "latency_ms": 0,
            "reason": "No Gemini vision key is set on the server. Paste or type the message instead.",
        }
    encoded = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": VISION_INSTRUCTIONS},
                    {"inline_data": {"mime_type": mime_type, "data": encoded}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 2048},
    }
    last_reason = "The screenshot could not be read."
    async with httpx.AsyncClient(timeout=max(REQUEST_TIMEOUT, 15.0)) as client:
        for model in _model_candidates():
            try:
                response = await client.post(
                    f"{API_ROOT}/models/{model}:generateContent",
                    headers={"x-goog-api-key": key, "content-type": "application/json"},
                    json=payload,
                )
            except httpx.HTTPError as exc:
                last_reason = f"Could not reach vision model ({exc.__class__.__name__})."
                continue
            if response.status_code != 200:
                last_reason = f"Vision call failed with HTTP {response.status_code}."
                if response.status_code in (401, 403):
                    break
                continue
            data = response.json()
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content", {}).get("parts", []) if candidates else []) or []
            text = "".join(part.get("text", "") for part in parts).strip()
            latency = int((time.monotonic() - started) * 1000)
            if not text:
                return {
                    "text": "",
                    "readable": False,
                    "model": model,
                    "latency_ms": latency,
                    "reason": "No readable client message was found in that image.",
                }
            return {
                "text": text,
                "readable": True,
                "model": model,
                "latency_ms": latency,
                "reason": "",
            }
    return {
        "text": "",
        "readable": False,
        "model": None,
        "latency_ms": int((time.monotonic() - started) * 1000),
        "reason": last_reason,
    }
