"""app/ai.py and app/metrics.py. httpx2 is mocked (MockTransport): no internet, no real key."""
import asyncio
import json
import logging
import threading

import httpx2
import pytest

from app import ai, metrics
from app.config import settings

FAKE_KEY = "gsk_test_key_never_logged"


@pytest.fixture(autouse=True)
def ai_settings(monkeypatch):
    """Groq with a fake key, and empty counters, for every test."""
    monkeypatch.setattr(settings, "AI_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GROQ_API_KEY", FAKE_KEY)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "AI_MODEL", "")
    monkeypatch.setattr(settings, "AI_TIMEOUT_SECONDS", 20)
    metrics.reset()
    yield
    metrics.reset()


def mock_ai(monkeypatch, handler):
    """Send every AI request to `handler(request) -> httpx2.Response`; returns the requests seen."""
    seen = []

    def record_and_answer(request):
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(ai, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(record_and_answer)))
    return seen


def chat_answer(content, finish_reason="stop"):
    return httpx2.Response(200, json={"choices": [
        {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}]})


def ask(**kwargs):
    return asyncio.run(ai.ask_json(system="You answer in JSON.", user="Tasks done: 3", **kwargs))


# --- Success -----------------------------------------------------------------

def test_success_sends_the_right_request(monkeypatch):
    seen = mock_ai(monkeypatch, lambda request: chat_answer('{"summary": "Good month", "tips": ["a"]}'))
    assert ask(max_tokens=500) == {"summary": "Good month", "tips": ["a"]}

    [request] = seen
    assert request.method == "POST"
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body == {
        "model": "openai/gpt-oss-120b",
        "messages": [{"role": "system", "content": "You answer in JSON."},
                     {"role": "user", "content": "Tasks done: 3"}],
        "temperature": 0.4,
        "max_tokens": 500,
        "response_format": {"type": "json_object"},
    }


def test_default_max_tokens_and_model_override(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODEL", "llama-3.3-70b-versatile")
    seen = mock_ai(monkeypatch, lambda request: chat_answer('{"ok": true}'))
    ask()
    body = json.loads(seen[0].content)
    assert body["model"] == "llama-3.3-70b-versatile"
    assert body["max_tokens"] == 800


@pytest.mark.parametrize("content", [
    '```json\n{"ok": true}\n```',
    '```\n{"ok": true}\n```',
    '  ```JSON{"ok": true}```  ',
])
def test_fenced_json(monkeypatch, content):
    mock_ai(monkeypatch, lambda request: chat_answer(content))
    assert ask() == {"ok": True}


def test_gemini_settings(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "gemini-fake-key")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    seen = mock_ai(monkeypatch, lambda request: chat_answer('{"ok": true}'))
    assert ask() == {"ok": True}

    [request] = seen
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert request.headers["Authorization"] == "Bearer gemini-fake-key"
    assert json.loads(request.content)["model"] == "gemini-2.5-flash"


# --- Failures ----------------------------------------------------------------

@pytest.mark.parametrize("content", ["not json at all", '{"ok": tru', "[1, 2, 3]", '"just a string"'])
def test_invalid_or_non_object_json(monkeypatch, content):
    mock_ai(monkeypatch, lambda request: chat_answer(content))
    with pytest.raises(ai.AiError, match="JSON"):
        ask()


def test_empty_answer_cut_off_at_max_tokens(monkeypatch):
    mock_ai(monkeypatch, lambda request: chat_answer(None, finish_reason="length"))
    with pytest.raises(ai.AiError, match="cut off"):
        ask()


def test_unexpected_response_shape(monkeypatch):
    mock_ai(monkeypatch, lambda request: httpx2.Response(200, json={"choices": []}))
    with pytest.raises(ai.AiError, match="unexpected shape"):
        ask()


def test_rate_limited_429(monkeypatch, caplog):
    mock_ai(monkeypatch, lambda request: httpx2.Response(429, json={"error": {
        "message": "Rate limit reached for model openai/gpt-oss-120b", "type": "tokens",
        "code": "rate_limit_exceeded"}}))
    with caplog.at_level(logging.WARNING, logger="listmates"), pytest.raises(ai.AiError) as caught:
        ask()
    assert "429" in str(caught.value)
    assert "rate_limit_exceeded" in str(caught.value)
    assert "429" in caplog.text


def test_wrong_key_401_never_shows_the_key(monkeypatch, caplog):
    mock_ai(monkeypatch, lambda request: httpx2.Response(401, json={"error": {
        "message": f"Invalid API Key {FAKE_KEY}", "type": "invalid_request_error", "code": "invalid_api_key"}}))
    with caplog.at_level(logging.DEBUG), pytest.raises(ai.AiError) as caught:
        ask()
    assert "401" in str(caught.value)
    assert FAKE_KEY not in str(caught.value)
    assert FAKE_KEY not in caplog.text
    assert "Tasks done" not in caplog.text  # the prompt is not logged either


def test_timeout(monkeypatch):
    def too_slow(request):
        raise httpx2.ReadTimeout("timed out", request=request)

    mock_ai(monkeypatch, too_slow)
    with pytest.raises(ai.AiError, match="No answer within 20 seconds"):
        ask()


def test_network_error(monkeypatch):
    def unreachable(request):
        raise httpx2.ConnectError("name resolution failed", request=request)

    mock_ai(monkeypatch, unreachable)
    with pytest.raises(ai.AiError, match="Could not reach the AI provider: ConnectError"):
        ask()


def test_missing_key_sends_nothing(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    seen = mock_ai(monkeypatch, lambda request: chat_answer('{"ok": true}'))
    with pytest.raises(ai.AiError, match="GROQ_API_KEY is not set"):
        ask()
    assert seen == []


def test_missing_gemini_key(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    with pytest.raises(ai.AiError, match="GEMINI_API_KEY is not set"):
        ask()


def test_unknown_provider(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "openai")
    with pytest.raises(ai.AiError, match="Unknown AI_PROVIDER"):
        ask()


# --- Metrics -----------------------------------------------------------------

def test_metrics_counted(monkeypatch):
    answers = iter([chat_answer('{"ok": true}'), chat_answer('{"ok": true}'), httpx2.Response(500)])
    mock_ai(monkeypatch, lambda request: next(answers))
    ask()
    ask()
    with pytest.raises(ai.AiError, match="500"):
        ask()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    with pytest.raises(ai.AiError):
        ask()  # a missing key is a failure too
    assert metrics.count("ai_success", minutes=5) == 2
    assert metrics.count("ai_failure", minutes=5) == 2


def test_metrics_rolling_window():
    for moment in (1000.0, 1500.0, 1590.0):
        metrics.record("x", now=moment)
    now = 1600.0
    assert metrics.count("x", minutes=11, now=now) == 3   # window starts at 940
    assert metrics.count("x", minutes=10, now=now) == 2   # starts at 1000: exactly 10 minutes old is out
    assert metrics.count("x", minutes=0.5, now=now) == 1  # starts at 1570
    assert metrics.count("x", minutes=0.1, now=now) == 0  # starts at 1594
    assert metrics.count("other", minutes=60, now=now) == 0


def test_metrics_forget_events_older_than_a_day():
    metrics.record("x", now=0.0)
    metrics.record("x", now=metrics.KEEP_SECONDS + 10)
    assert metrics.count("x", minutes=10_000, now=metrics.KEEP_SECONDS + 20) == 1


def test_metrics_thread_safe():
    def record_many():
        for _ in range(2000):
            metrics.record("y")

    threads = [threading.Thread(target=record_many) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert metrics.count("y", minutes=60) == 16_000
