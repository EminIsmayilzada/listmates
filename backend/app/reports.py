"""The AI monthly report (issue #22).

Code computes every number (app/report_stats.py); the AI only gets those numbers as JSON and writes
a headline, observations, a comparison and tips. No list titles, tasks or notes are ever sent.
If the AI fails, the report is still saved with its stats and ai = None.
"""
import json
import logging
from datetime import datetime

from app import ai, emails, metrics, store
from app.models import Report
from app.report_stats import compute_stats, last_month, month_bounds

logger = logging.getLogger("listmates")

SYSTEM_PROMPT = (
    "You are a friendly productivity coach for a university student. Use ONLY the numbers in the "
    "JSON you receive; never invent numbers, tasks or names. Reply with JSON: "
    '{"headline": max 80 characters, "observations": [3 short sentences], '
    '"comparison": one sentence comparing with the previous month, "tips": [3 short practical tips]}. '
    "Write in English. Only if you are asked for Azerbaijani, write Azerbaijani (with letters like ə), never "
    "Turkish."
)
# gpt-oss is a reasoning model: its reasoning counts toward this limit too.
REPORT_MAX_TOKENS = 3000
HEADLINE_MAX = 80
SENTENCE_MAX = 240  # observations, comparison and tips: longer ones are cut
LIST_LENGTH = 3  # observations and tips


def _sentence(value, field: str, limit: int = SENTENCE_MAX) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ai.AiError(f'The AI\'s "{field}" is not a non-empty string')
    return value.strip()[:limit].rstrip()


def _three_sentences(value, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
        raise ai.AiError(f'The AI\'s "{field}" is not a list of strings')
    cleaned = [entry.strip()[:SENTENCE_MAX].rstrip() for entry in value if entry.strip()]
    if len(cleaned) < LIST_LENGTH:
        raise ai.AiError(f'The AI gave {len(cleaned)} "{field}"; {LIST_LENGTH} are needed')
    return cleaned[:LIST_LENGTH]


def clean_ai_answer(answer: dict) -> dict:
    """The AI's answer in the report's shape, with long strings cut. AiError if the shape is wrong."""
    return {
        "headline": _sentence(answer.get("headline"), "headline", HEADLINE_MAX),
        "observations": _three_sentences(answer.get("observations"), "observations"),
        "comparison": _sentence(answer.get("comparison"), "comparison"),
        "tips": _three_sentences(answer.get("tips"), "tips"),
    }


def to_text(report_ai: dict | None) -> str:
    """Plain-text version of the AI part (headline, observations, tips), e.g. for an email."""
    if report_ai is None:
        return ""
    lines = [report_ai["headline"], ""]
    lines += [f"- {sentence}" for sentence in report_ai["observations"]]
    lines += ["", "Tips:"]
    lines += [f"- {tip}" for tip in report_ai["tips"]]
    return "\n".join(lines)


async def _ask_ai(user_id: str, month: str, stats: dict) -> dict | None:
    """The AI part of the report, or None if the AI failed or answered in the wrong shape."""
    try:
        answer = await ai.ask_json(SYSTEM_PROMPT, json.dumps(stats, ensure_ascii=False),
                                   max_tokens=REPORT_MAX_TOKENS)
    except ai.AiError as error:  # ask_json has already logged it and recorded "ai_failure"
        logger.warning("Monthly report for %s %s saved without AI: %s", user_id, month, error)
        return None
    try:
        return clean_ai_answer(answer)
    except ai.AiError as error:
        # ask_json counted a success, but the answer can't be used: a failure, and "ai_unusable" so
        # app/monitoring.py counts this call once.
        metrics.record("ai_failure")
        metrics.record("ai_unusable")
        logger.warning("Monthly report for %s %s saved without AI: %s", user_id, month, error)
        return None


async def generate_report(user_id: str, month: str) -> Report:
    """Compute the stats, ask the AI, and create or replace the user's report for the month.

    Raises ValueError for a badly formed month (from compute_stats). AI problems never raise.
    """
    stats = await compute_stats(user_id, month)
    report_ai = await _ask_ai(user_id, month, stats)
    return await store.save_report(user_id, month, stats, report_ai, to_text(report_ai))


async def generate_all_reports(now: datetime | None = None) -> dict[str, int]:
    """The monthly job (app/scheduler.py): last month's report for every user with events in it,
    also sent by email (app/emails.py; not to users with emailOptOut, and never failing the job).

    One user at a time, so the AI provider is not flooded. A failure is logged and the job goes on.
    Returns how many reports were made and how many failed.
    """
    month = last_month(now)
    start, end = month_bounds(month)
    generated = failed = 0
    for user_id in await store.users_with_activity(start, end):
        try:
            report = await generate_report(user_id, month)
            generated += 1
        except Exception:
            failed += 1
            logger.exception("Monthly report for %s %s failed", user_id, month)
            continue
        await emails.send_report_email(user_id, store.report_to_api(report))
    logger.info("Monthly reports for %s: %d made, %d failed", month, generated, failed)
    return {"generated": generated, "failed": failed}
