"""The daily games (issues #17-#19, #21): the Daily Word (guess today's 5-letter word in 6 tries,
see how the people you follow did, remind those who haven't played) and the daily Sudoku.

The word's answer is never sent until the player's game is over, the Sudoku's solution never,
and nobody sees another player's guesses.
"""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Request

from app import dates, store
from app.auth import get_current_user
from app.envelope import (already_played, game_already_finished, reminder_already_sent, success,
                          user_not_found, validation_error)
from app.games import streaks, sudoku, words
from app.models import Puzzle, PuzzleResult
from app.models.base import utcnow
from app.notify import notify
from app.validation import check_guess_body, check_sudoku_body, parse_json_object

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
    today = dates.today_in_baku()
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


# --- Leaderboard and reminders (issues #18, #19) ---------------------------------

def leaderboard_row(person: dict, result: PuzzleResult | None, my_id: str, today: date,
                    reminded: set[str]) -> dict:
    """One person's line on today's leaderboard. Only counts and the score: never their guesses."""
    played = result is not None  # a result is made on the first guess
    finished = played and result.finished
    is_me = person["id"] == my_id
    return {
        "userId": person["id"],
        "name": person["name"],
        "avatarUrl": person["avatarUrl"],
        "played": played,
        "finished": finished,
        "solved": finished and result.solved,
        "guessesUsed": len(result.guesses) if played else 0,
        "score": result.score if finished else None,
        "currentStreak": streaks.shown_streak(person, today)["current"],
        "isMe": is_me,
        # Everyone else on the board is someone I follow (accepted).
        "canRemind": not is_me and not played and person["id"] not in reminded,
    }


def leaderboard_order(row: dict) -> tuple:
    """Solved (fewest guesses first), then finished but not solved, then still playing, then not
    played. Ties by name."""
    if row["solved"]:
        group = 0
    elif row["finished"]:
        group = 1
    elif row["played"]:
        group = 2
    else:
        group = 3
    return group, row["guessesUsed"] if row["solved"] else 0, row["name"].casefold(), row["userId"]


@router.get("/word/leaderboard", summary="Today's word game for you and the people you follow")
async def word_leaderboard(user: dict = Depends(get_current_user)):
    puzzle = await todays_word_puzzle()
    today = date.fromisoformat(puzzle.date)
    people = await store.get_people([user["id"], *await store.following_ids(user["id"])])
    results = await store.get_puzzle_results(puzzle.id, [person["id"] for person in people])
    reminded = await store.reminded_user_ids(user["id"], *dates.day_bounds(today))
    rows = [leaderboard_row(person, results.get(person["id"]), user["id"], today, reminded)
            for person in people]
    return success(sorted(rows, key=leaderboard_order), "Today's leaderboard.")


@router.post("/remind/{user_id}", status_code=201,
             summary="Remind someone you follow to play today's Daily Word")
async def remind(user_id: str, user: dict = Depends(get_current_user)):
    # Someone I don't follow gets the same 404 as an ID that doesn't exist.
    if not await store.is_accepted_follower(user["id"], user_id):
        raise user_not_found(user_id)
    people = await store.get_people([user_id])
    if not people:  # a follow left behind by a deleted account
        raise user_not_found(user_id)
    name = people[0]["name"]

    puzzle = await todays_word_puzzle()
    if await store.get_puzzle_result(puzzle.id, user_id) is not None:
        raise already_played(name)
    if user_id in await store.reminded_user_ids(user["id"], *dates.day_bounds(date.fromisoformat(puzzle.date))):
        raise reminder_already_sent(name)

    await notify(user_id, "game_reminder", actor_id=user["id"],
                 text=f"{user['name']} reminded you to play today's Daily Word.")
    return success({"userId": user_id, "name": name}, f"Reminder sent to {name}.", status_code=201)


# --- Daily Sudoku (issue #21) -------------------------------------------------------

# We read the body ourselves (after the sign-in check), so this only tells Swagger at /docs
# what a body looks like.
SUDOKU_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object", "required": ["grid"], "additionalProperties": False, "properties": {
        "grid": {"type": "array", "minItems": 81, "maxItems": 81,
                 "items": {"type": "integer", "minimum": 0, "maximum": 9},
                 "description": "The whole board, row by row, 0 for an empty cell. The given numbers "
                                "must be kept."}}},
    "example": {"grid": [int(digit) for digit in sudoku.PUZZLES[0]["puzzle"]]},
}}}}


async def todays_sudoku_puzzle() -> Puzzle:
    """Today's Sudoku (Baku day), made on first use with the solution stored alongside."""
    today = dates.today_in_baku()
    chosen = sudoku.daily_sudoku(today)
    return await store.get_or_create_puzzle(today.isoformat(), "sudoku", data={"puzzle": chosen["puzzle"]},
                                            solution={"solution": chosen["solution"]})


def sudoku_state(puzzle: Puzzle, result: PuzzleResult, streak: dict) -> dict:
    """What GET /sudoku/today returns. Never the solution; score stays null until solved."""
    return {
        "date": puzzle.date,
        "puzzle": sudoku.to_grid(puzzle.data["puzzle"]),
        "finished": result.finished,
        "solved": result.solved,
        "checks": result.checks,
        "score": result.score if result.finished else None,
        "streak": streak,
    }


@router.get("/sudoku/today", summary="Today's Sudoku: the givens, your checks and your streak")
async def sudoku_today(user: dict = Depends(get_current_user)):
    puzzle = await todays_sudoku_puzzle()
    # Opening the puzzle starts the clock (made once: later calls return the same result).
    result = await store.start_puzzle_result(puzzle, user["id"])
    streak = streaks.shown_streak(await store.get_streak(user["id"]), date.fromisoformat(puzzle.date))
    return success(sudoku_state(puzzle, result, streak), "Today's Sudoku.")


@router.post("/sudoku/check", summary="Check your Sudoku board", openapi_extra=SUDOKU_BODY_DOCS)
async def sudoku_check(request: Request, user: dict = Depends(get_current_user)):
    grid = check_sudoku_body(parse_json_object(await request.body()))
    puzzle = await todays_sudoku_puzzle()
    changed = sudoku.changed_givens(grid, sudoku.to_grid(puzzle.data["puzzle"]))
    if changed:
        raise validation_error([{"field": "grid", "message": "The given numbers can't be changed.",
                                 "cells": changed}])
    solution = sudoku.to_grid(puzzle.solution["solution"])
    wrong = sudoku.wrong_cells(grid, solution)
    solved = grid == solution
    result = await store.start_puzzle_result(puzzle, user["id"])

    # Same pattern as the word game: if another check lands between our read and our write,
    # read again and redo. Every retry means a check was counted, so this ends.
    while True:
        if result.finished:
            raise game_already_finished("Sudoku")
        checks = result.checks + 1
        finish = None
        if solved:
            now = utcnow()
            finish = {"solved": True, "score": sudoku.sudoku_score(checks),
                      "durationSeconds": _seconds_between(result.startedAt, now), "finishedAt": now}
        if await store.add_sudoku_check(result.id, result.checks, finish):
            break
        result = await store.get_puzzle_result(puzzle.id, user["id"])

    if finish is not None:
        # Only the request that solved it gets here, so this happens once per game.
        await streaks.record_game_day(user["id"], date.fromisoformat(puzzle.date))
        await store.log_activity(user["id"], "game_played", data={
            "kind": "sudoku", "solved": True, "score": finish["score"],
            "durationSeconds": finish["durationSeconds"]})
        message = f"Solved! You scored {finish['score']} points."
    elif wrong:
        message = "1 cell is wrong." if len(wrong) == 1 else f"{len(wrong)} cells are wrong."
    else:
        message = "No mistakes so far. Keep going!"
    return success({"wrongCells": wrong, "solved": solved, "checks": checks}, message)
