"""The one AI client for the whole app: OpenAI-compatible Chat Completions over httpx2.

Groq is the default provider and Gemini the backup (AI_PROVIDER in backend/.env).
Send numbers and task titles only, never note contents; the AI never invents numbers (CLAUDE.md).

    data = await ai.ask_json(system="You write short reports. Answer in JSON.", user="...")

Every failure raises AiError. Messages and logs never contain the API key or the prompt.
The tests replace _make_client, so they never call a real AI.

Manual check with your real key from backend/.env (run from backend/):  python -m app.ai
"""
import json
import logging
import re
from dataclasses import dataclass

import httpx2

from app import metrics
from app.config import settings

logger = logging.getLogger("listmates")

TEMPERATURE = 0.4


@dataclass(frozen=True)
class Provider:
    base_url: str
    default_model: str
    key_setting: str  # the name of the setting that holds the API key


PROVIDERS = {
    "groq": Provider("https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "GROQ_API_KEY"),
    "gemini": Provider("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash",
                       "GEMINI_API_KEY"),
}

# ```json ... ``` around the answer (some models add it even in JSON mode)
FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


class AiError(Exception):
    """The AI could not give an answer. The message is safe to log: no key, no prompt."""


def _make_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=settings.AI_TIMEOUT_SECONDS)


def _provider() -> tuple[str, Provider, str, str]:
    """(provider name, provider, model, API key) from the settings."""
    name = settings.AI_PROVIDER.strip().lower()
    provider = PROVIDERS.get(name)
    if provider is None:
        raise AiError(f"Unknown AI_PROVIDER {settings.AI_PROVIDER!r}; use groq or gemini")
    key = getattr(settings, provider.key_setting)
    if not key:
        raise AiError(f"{provider.key_setting} is not set in backend/.env")
    return name, provider, settings.AI_MODEL.strip() or provider.default_model, key


async def ask_json(system: str, user: str, max_tokens: int = 800) -> dict:
    """Ask the AI and return its answer, which must be one JSON object.

    Records "ai_success" or "ai_failure" in app/metrics.py. Raises AiError on any problem.
    """
    try:
        name, provider, model, key = _provider()
    except AiError as error:
        logger.warning("AI request not sent: %s", error)
        metrics.record("ai_failure")
        raise
    try:
        answer = await _post(provider, model, key, system, user, max_tokens)
    except AiError as error:
        logger.warning("AI request failed (%s, %s): %s", name, model, error)
        metrics.record("ai_failure")
        raise
    metrics.record("ai_success")
    return answer


async def _post(provider: Provider, model: str, key: str, system: str, user: str, max_tokens: int) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": TEMPERATURE,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    try:
        async with _make_client() as client:
            response = await client.post(f"{provider.base_url}/chat/completions", json=body,
                                         headers={"Authorization": f"Bearer {key}"})
    except httpx2.TimeoutException:
        raise AiError(f"No answer within {settings.AI_TIMEOUT_SECONDS:g} seconds") from None
    except httpx2.HTTPError as exc:
        raise AiError(f"Could not reach the AI provider: {type(exc).__name__}") from None

    if response.status_code != 200:
        raise AiError(f"The AI provider answered {response.status_code} ({_error_code(response)})")
    return _parse_answer(response)


def _parse_answer(response: httpx2.Response) -> dict:
    try:
        choice = response.json()["choices"][0]
        content = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise AiError("The AI provider sent a response in an unexpected shape") from None
    if not isinstance(content, str) or not content.strip():
        reason = " (cut off at max_tokens)" if choice.get("finish_reason") == "length" else ""
        raise AiError(f"The AI sent an empty answer{reason}")

    text = content.strip()
    fenced = FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    try:
        answer = json.loads(text)
    except ValueError:
        reason = " (cut off at max_tokens)" if choice.get("finish_reason") == "length" else ""
        raise AiError(f"The AI's answer is not valid JSON{reason}") from None
    if not isinstance(answer, dict):
        raise AiError(f"The AI's answer is JSON but not an object (got {type(answer).__name__})")
    return answer


def _error_code(response: httpx2.Response) -> str:
    """The provider's short error type or code (e.g. rate_limit_exceeded), never its full message."""
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return "no details"
    if isinstance(error, dict):
        return str(error.get("code") or error.get("type") or error.get("status") or "no details")
    return "no details"


# --- Manual check: python -m app.ai -------------------------------------------

async def _manual_check() -> None:
    name, _, model, _ = _provider()
    print(f"Asking {name} ({model})...")
    answer = await ask_json(
        system="You are a test endpoint. Reply with one JSON object only.",
        user='Return exactly this JSON with the sum filled in as a number: {"ok": true, "sum": 2 + 3}',
        max_tokens=300,
    )
    print(json.dumps(answer, indent=2))


if __name__ == "__main__":
    import asyncio
    import sys

    try:
        asyncio.run(_manual_check())
    except AiError as error:
        sys.exit(f"AI check failed: {error}")
