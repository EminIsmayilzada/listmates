"""Sending email with the Gmail API (issue #16).

Every email goes out from ONE sender account: GMAIL_SENDER_EMAIL, with the refresh token that
scripts/gmail_authorize.py printed for it (GMAIL_SENDER_REFRESH_TOKEN).

    sent = await gmail.send_email("leyla@example.com", "Subject", "<p>HTML</p>", "Plain text")

send_email never raises: a failure is logged and counted as "gmail_failed" in app/metrics.py, so it
can never break the request that wanted the email. Without the settings it skips (logged once).
Logs never contain tokens or the receiver's address. The tests replace google_api._make_client.
"""
import base64
import logging
from email.message import EmailMessage
from email.utils import formataddr

from app import google_api, metrics
from app.config import settings

logger = logging.getLogger("listmates")

SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
SENDER_NAME = "ListMates"
# The sender's access token is cached in app/google_api.py under this key; no user ID has a colon.
SENDER_CACHE_KEY = "gmail:sender"

_warned_not_configured = False


def is_configured() -> bool:
    return all([settings.GMAIL_SENDER_REFRESH_TOKEN, settings.GMAIL_SENDER_EMAIL,
                settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET])


def build_message(to: str, subject: str, html: str, text: str) -> EmailMessage:
    """A multipart/alternative email: plain text first, then the HTML version."""
    message = EmailMessage()
    message["From"] = formataddr((SENDER_NAME, settings.GMAIL_SENDER_EMAIL))
    message["To"] = to
    message["Subject"] = " ".join(subject.split())  # no line breaks in a header
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    return message


def encode_message(message: EmailMessage) -> str:
    """The whole message, base64url-encoded, as Gmail's "raw" field wants it."""
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


async def send_email(to: str, subject: str, html: str, text: str) -> bool:
    """Send one email from the sender account. True if Gmail accepted it; False otherwise."""
    global _warned_not_configured
    if not is_configured():
        if not _warned_not_configured:
            logger.info("Gmail is not set up (GMAIL_SENDER_* in backend/.env): emails are skipped")
            _warned_not_configured = True
        return False

    try:
        raw = encode_message(build_message(to, subject, html, text))
        await google_api.request_with_refresh_token(SENDER_CACHE_KEY, settings.GMAIL_SENDER_REFRESH_TOKEN,
                                                    "POST", SEND_URL, json={"raw": raw})
    except google_api.GoogleReconnectNeeded:
        metrics.record("gmail_failed")
        logger.error("Gmail refused GMAIL_SENDER_REFRESH_TOKEN (invalid_grant): run "
                     "scripts/gmail_authorize.py again and update backend/.env")
        return False
    except Exception as error:  # never break the caller
        metrics.record("gmail_failed")
        logger.warning("Gmail send failed (%s, %s)", type(error).__name__, getattr(error, "status", None))
        return False
    return True
