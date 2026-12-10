"""AI helpers on a list (issue #23). Every AI call goes through app/ai.py."""
import logging

from fastapi import APIRouter, Depends

from app import ai, metrics
from app.auth import get_current_user
from app.envelope import ai_unavailable, item_not_found, success
from app.permissions import get_owned_list
from app.validation import check_item_id, check_list_id

logger = logging.getLogger("listmates")

router = APIRouter(prefix="/api/v1/lists", tags=["ai"])

STEPS_SYSTEM_PROMPT = (
    "You split a to-do task into small, concrete steps someone can do one by one. "
    'Reply with JSON only: {"steps": ["..."]}. Give 3 to 7 steps, each under 100 characters, '
    "starting with a verb, in the same language as the task. Azerbaijani tasks must be answered in "
    "Azerbaijani (with letters like ə), never in Turkish."
)
# gpt-oss is a reasoning model: its reasoning counts toward this limit too.
STEPS_MAX_TOKENS = 1500
MIN_STEPS = 3
MAX_STEPS = 7
MAX_STEP_LENGTH = 120  # the same limit as a task's text


def clean_steps(answer: dict) -> list[str]:
    """The usable steps from the AI's answer, or AiError if there are not enough.

    "steps" must be a list of strings. Each is stripped and cut to MAX_STEP_LENGTH characters,
    empty ones are dropped, and at most MAX_STEPS are kept.
    """
    steps = answer.get("steps")
    if not isinstance(steps, list) or not all(isinstance(step, str) for step in steps):
        raise ai.AiError('The AI\'s answer has no "steps" list of strings')
    cleaned = [step.strip()[:MAX_STEP_LENGTH].strip() for step in steps]
    cleaned = [step for step in cleaned if step][:MAX_STEPS]
    if len(cleaned) < MIN_STEPS:
        raise ai.AiError(f"The AI gave {len(cleaned)} usable steps; at least {MIN_STEPS} are needed")
    return cleaned


@router.post("/{list_id}/items/{item_id}/break-into-steps",
             summary="Suggest smaller steps for a task (owner only; nothing is saved)")
async def break_into_steps(list_id: str, item_id: str, user: dict = Depends(get_current_user)):
    check_list_id(list_id)
    check_item_id(item_id)
    existing = await get_owned_list(user, list_id)
    item = next((item for item in existing["items"] if item["id"] == item_id), None)
    if item is None:
        raise item_not_found(item_id)

    # Only the task's text goes to the AI: never the notes, title, description or other tasks.
    try:
        answer = await ai.ask_json(STEPS_SYSTEM_PROMPT, item["text"], max_tokens=STEPS_MAX_TOKENS)
    except ai.AiError as error:  # ask_json has already recorded "ai_failure"
        logger.warning("Break into steps failed for %s/%s: %s", list_id, item_id, error)
        raise ai_unavailable() from None
    try:
        steps = clean_steps(answer)
    except ai.AiError as error:
        # ask_json counted a success (valid JSON), but the steps can't be used: count it as a failure too,
        # and as "ai_unusable" so app/monitoring.py counts this call once.
        metrics.record("ai_failure")
        metrics.record("ai_unusable")
        logger.warning("Break into steps failed for %s/%s: %s", list_id, item_id, error)
        raise ai_unavailable() from None

    # Nothing is saved: the frontend adds the steps the user accepts with PUT /lists/{id}.
    return success({"listId": list_id, "itemId": item_id, "task": item["text"], "steps": steps},
                   "Here are some steps.")
