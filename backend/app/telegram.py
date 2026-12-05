"""Sending monitoring alerts to a Telegram chat (issue #24). Only app/monitoring.py uses it.

    sent = await telegram.send_message("[ALERT] ...")

Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in backend/.env (docs/monitoring.md says how to get
them). Without them it skips (logged once). send_message never raises.

The bot token is part of the request URL, so it must never reach a log: errors are logged by type
and status only, and httpx2's own "HTTP Request: POST <url>" lines for Telegram are dropped.
The tests replace _make_client, so they never call Telegram.
"""
import logging

import httpx2

from app.config import settings

logger = logging.getLogger("listmates")

API_HOST = "api.telegram.org"
TIMEOUT_SECONDS = 10
MAX_LENGTH = 4096  # Telegram refuses longer messages

_warned_not_configured = False


class _HideTelegramRequests(logging.Filter):
    """httpx2 logs every request's full URL at INFO; for Telegram that URL holds the bot token."""

    def filter(self, record: logging.LogRecord) -> bool:
        return API_HOST not in record.getMessage()


logging.getLogger("httpx2").addFilter(_HideTelegramRequests())


def is_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN.strip() and settings.TELEGRAM_CHAT_ID.strip())


def _make_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=TIMEOUT_SECONDS)


def _send_url() -> str:
    return f"https://{API_HOST}/bot{settings.TELEGRAM_BOT_TOKEN.strip()}/sendMessage"


def _reason(response: httpx2.Response) -> str:
    """Telegram's short error description (e.g. "Bad Request: chat not found"); it never holds the token."""
    try:
        description = response.json().get("description", "")
    except (ValueError, AttributeError):
        description = ""
    return str(description)[:120] or "no description"


async def send_message(text: str) -> bool:
    """Send `text` to the chat. True if Telegram accepted it; False if not set up or it failed."""
    global _warned_not_configured
    if not is_configured():
        if not _warned_not_configured:
            logger.info("Telegram is not set up (TELEGRAM_* in backend/.env): monitoring alerts are only logged")
            _warned_not_configured = True
        return False

    body = {"chat_id": settings.TELEGRAM_CHAT_ID.strip(), "text": text[:MAX_LENGTH],
            "disable_web_page_preview": True}
    try:
        async with _make_client() as client:
            response = await client.post(_send_url(), json=body)
    except Exception as error:  # never str(error): an httpx2 error can contain the URL, and so the token
        logger.warning("Telegram message not sent (%s)", type(error).__name__)
        return False
    if response.status_code != 200:
        logger.warning("Telegram message not sent (%s, %s)", response.status_code, _reason(response))
        return False
    return True
