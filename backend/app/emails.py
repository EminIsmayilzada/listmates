"""Which emails go to whom (issue #16). Templates: app/email_templates.py. Sending: app/gmail.py.

Nobody with emailOptOut gets an email. These functions never raise: email must never break the
request or the job that wanted it.
"""
import logging
from typing import Literal

from app import email_templates, gmail, store
from app.config import settings

logger = logging.getLogger("listmates")

Outcome = Literal["sent", "opted_out", "no_user", "failed"]


def _url(path: str) -> str:
    return settings.FRONTEND_URL.rstrip("/") + path


async def _send(user_id: str, build) -> Outcome:
    """Email the user what build() makes, unless they opted out. build gets nothing; it returns an Email."""
    try:
        receiver = await store.email_recipient(user_id)
        if receiver is None:
            return "no_user"
        if receiver["emailOptOut"]:
            return "opted_out"
        email = build()
        sent = await gmail.send_email(receiver["email"], email.subject, email.html, email.text)
    except Exception as error:  # e.g. the database; gmail.send_email itself never raises
        logger.warning("Email to %s not sent (%s)", user_id, type(error).__name__)
        return "failed"
    return "sent" if sent else "failed"


async def send_nudge_email(to_id: str, nudger_name: str, task_text: str, list_id: str,
                           emoji: str | None = None) -> Outcome:
    """After a nudge (app/routes/social.py, as a background task)."""
    return await _send(to_id, lambda: email_templates.nudge_email(
        nudger_name, task_text, _url(f"/lists/{list_id}"), _url("/settings"), emoji))


async def send_report_email(user_id: str, report: dict) -> Outcome:
    """A monthly report (store.report_to_api shape): from the monthly job and POST /reports/{month}/email."""
    return await _send(user_id, lambda: email_templates.report_email(report, _url("/report"), _url("/settings")))
