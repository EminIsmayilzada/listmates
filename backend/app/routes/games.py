"""The daily games (issue #17). For now the Daily Word: guess today's 5-letter word in 6 tries.

The answer is never sent until the player's game is over.
"""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Request

from app import store
from app.auth import get_current_user
from app.envelope import game_already_finished, success
from app.games import streaks, words
from app.models import Puzzle, PuzzleResult
from app.models.base import utcnow
from app.validation import check_guess_body, parse_json_object

router = APIRouter(prefix="/api/v1/games", tags=["games"])

# We read the body ourselves (after the sign-in check), so this only tells Swagger at /docs
# what a body looks like.
GUESS_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "required": ["guess"], "additionalProperties": False, "properties": {
        "guess": {"type": "string", "minLength": 5, "maxLength": 5, "pattern": "^[A-Za-z]{5}$",
                  "description": "A 5-letter word from the word list (capitals are fine)."}}},
    "example": {"guess": "crane"},
}}}}

FIRST_TRY_SCORE = 100
POINTS_PER_EXTRA_GUESS = 15


def word_score(guess_count: int) -> int:
    """100 for a first-try win, 15 less for each extra guess (25 on the 6th)."""
    return FIRST_TRY_SCORE - (guess_count - 1) * POINTS_PER_EXTRA_GUESS


def _seconds_between(start: datetime | None, end: datetime) -> int | None:
    if start is None:
        return None
    if start.tzinfo is None:  # MongoDB (and mongomock) give naive datetimes; they are UTC
        start = start.replace(tzinfo=timezone.utc)
    return max(0, int((end - start).total_seconds()))


async def todays_word_puzzle() -> Puzzle:
    """Today's word puzzle (Baku day), made on first use. The answer is stored in its solution,
    so it never changes for the day, even if the word lists are edited."""
    today = words.today_in_baku()
    return await store.get_or_create_puzzle(
        today.isoformat(), "word",
        data={"length": words.WORD_LENGTH, "maxGuesses": words.MAX_GUESSES},
        solution={"word": words.daily_word(today)})


def word_game_state(puzzle: Puzzle, result: PuzzleResult | None, streak: dict) -> dict:
    """What GET /word/today and POST /word/guess return. `answer` and `score` stay null until
    the game is over."""
    answer = puzzle.solution["word"]
    guesses = result.guesses if result else []
    finished = bool(result and result.finished)
    return {
        "date": puzzle.date,
        "length": puzzle.data["length"],
        "maxGuesses": puzzle.data["maxGuesses"],
        "guesses": [{"word": guess, "result": words.score_guess(guess, answer)} for guess in guesses],
        "finished": finished,
        "solved": finished and result.solved,
        "answer": answer if finished else None,
        "score": result.score if finished else None,
        "streak": streak,
    }


@router.get("/word/today", summary="Today's word game: your guesses so far and your streak")
async def word_today(user: dict = Depends(get_current_user)):
    puzzle = await todays_word_puzzle()
    result = await store.get_puzzle_result(puzzle.id, user["id"])
    streak = streaks.shown_streak(await store.get_streak(user["id"]), date.fromisoformat(puzzle.date))
    return success(word_game_state(puzzle, result, streak), "Today's word game.")


@router.post("/word/guess", summary="Guess today's word", openapi_extra=GUESS_BODY_DOCS)
async def word_guess(request: Request, user: dict = Depends(get_current_user)):
    guess = check_guess_body(parse_json_object(await request.body()))
    puzzle = await todays_word_puzzle()
    day = date.fromisoformat(puzzle.date)
    answer = puzzle.solution["word"]
    result = await store.start_puzzle_result(puzzle, user["id"])

    # If another request changes the game between our read and our write, read it again and redo
    # the decision. Each retry means a guess was saved, so this ends after at most 6 rounds.
    while True:
        if result.finished:
            raise game_already_finished()
        guess_count = len(result.guesses) + 1
        solved = guess == answer
        finish = None
        if solved or guess_count >= words.MAX_GUESSES:
            now = utcnow()
            finish = {"solved": solved, "score": word_score(guess_count) if solved else 0,
                      "durationSeconds": _seconds_between(result.startedAt, now), "finishedAt": now}
        if await store.add_word_guess(result.id, len(result.guesses), guess, finish):
            break
        result = await store.get_puzzle_result(puzzle.id, user["id"])

    if finish is None:
        streak = streaks.shown_streak(await store.get_streak(user["id"]), day)
        left = words.MAX_GUESSES - guess_count
        message = f"Not yet. {left} {'guess' if left == 1 else 'guesses'} left."
    else:
        # Only the request that finished the game gets here, so this happens once per game.
        streak = await streaks.record_game_day(user["id"], day)
        await store.log_activity(user["id"], "game_played", data={
            "kind": "word", "solved": finish["solved"], "score": finish["score"],
            "durationSeconds": finish["durationSeconds"]})
        message = (f"You got it in {guess_count}!" if solved
                   else f"Out of guesses. The word was {answer.upper()}.")

    result = await store.get_puzzle_result(puzzle.id, user["id"])
    return success(word_game_state(puzzle, result, streak), message)
