"""The daily Sudoku (issue #21): the puzzle file, the two endpoints, scoring and streaks."""
import json
import random
from datetime import date

import pytest

from app import dates, store
from app.games import sudoku, words
from app.games.sudoku_solver import count_solutions, is_valid_solution
from app.models import ActivityEvent, Puzzle
from tests.conftest import auth

TODAY = date(2026, 12, 3)


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(dates, "today_in_baku", lambda: TODAY)


def todays():
    """(givens, solution) of TODAY's puzzle as lists of ints."""
    chosen = sudoku.daily_sudoku(TODAY)
    return sudoku.to_grid(chosen["puzzle"]), sudoku.to_grid(chosen["solution"])


def check(client, grid, who="a"):
    return client.post("/api/v1/games/sudoku/check", json={"grid": grid}, headers=auth(who))


def sudoku_today(client, who="a"):
    response = client.get("/api/v1/games/sudoku/today", headers=auth(who))
    assert response.status_code == 200, response.text
    return response


def empty_cells(givens):
    return [index for index, value in enumerate(givens) if value == 0]


# --- The puzzle file --------------------------------------------------------------

def test_file_has_60_good_puzzles():
    entries = json.loads(sudoku.DATA_FILE.read_text(encoding="utf-8"))
    assert len(entries) == 60
    assert len({entry["puzzle"] for entry in entries}) == 60
    for entry in entries:
        assert set(entry) == {"puzzle", "solution"}
        puzzle, solution = sudoku.to_grid(entry["puzzle"]), sudoku.to_grid(entry["solution"])
        assert len(puzzle) == len(solution) == 81
        assert 30 <= sum(1 for value in puzzle if value) <= 36
        assert is_valid_solution(solution)
        assert all(value in (0, solution[index]) for index, value in enumerate(puzzle))


@pytest.mark.parametrize("number", [0, 1, 17, 29, 42, 59])
def test_checked_puzzles_have_exactly_one_solution(number):
    assert count_solutions(sudoku.to_grid(sudoku.PUZZLES[number]["puzzle"])) == 1


def test_solver_counts():
    puzzle, solution = todays()
    assert count_solutions(solution) == 1  # already solved
    assert count_solutions([0] * 81) == 2  # stops counting at the limit
    broken = list(solution)
    broken[1] = broken[0]  # two equal numbers in the first row
    assert count_solutions(broken) == 0
    assert not is_valid_solution(broken)


def test_daily_sudoku_is_deterministic():
    order = list(range(60))
    random.Random("listmates-sudoku").shuffle(order)
    assert sudoku.daily_sudoku(date(2026, 1, 1)) == sudoku.PUZZLES[order[0]]
    assert sudoku.daily_sudoku(TODAY) == sudoku.PUZZLES[order[(TODAY - date(2026, 1, 1)).days % 60]]
    assert sudoku.daily_sudoku(date(2026, 1, 2)) != sudoku.daily_sudoku(date(2026, 1, 1))


@pytest.mark.parametrize("checks, score", [(1, 100), (2, 95), (5, 80), (13, 40), (30, 40)])
def test_score(checks, score):
    assert sudoku.sudoku_score(checks) == score


# --- GET /games/sudoku/today --------------------------------------------------------

def test_today_has_givens_and_no_solution(client):
    givens, solution = todays()
    response = sudoku_today(client)
    data = response.json()["data"]
    assert data == {"date": "2026-12-03", "puzzle": givens, "finished": False, "solved": False,
                    "checks": 0, "score": None, "streak": {"current": 0, "longest": 0}}
    assert "solution" not in response.text
    assert "".join(map(str, solution)) not in response.text
    assert response.json()["message"] == "Today's Sudoku."


def test_same_puzzle_for_everyone(client):
    assert sudoku_today(client, "a").json()["data"]["puzzle"] == sudoku_today(client, "b").json()["data"]["puzzle"]
    assert client.portal.call(Puzzle.find({"kind": "sudoku"}).count) == 1


def test_needs_sign_in(client):
    assert client.get("/api/v1/games/sudoku/today").status_code == 401
    assert client.post("/api/v1/games/sudoku/check", json={"grid": [0] * 81}).status_code == 401


# --- POST /games/sudoku/check -------------------------------------------------------

def test_wrong_cells(client):
    givens, solution = todays()
    grid = list(givens)
    first, second, third = empty_cells(givens)[:3]
    grid[first] = solution[first]  # right
    grid[second] = solution[second] % 9 + 1  # wrong
    grid[third] = solution[third]  # right
    response = check(client, grid)
    assert response.status_code == 200
    assert response.json()["data"] == {"wrongCells": [second], "solved": False, "checks": 1}
    assert response.json()["message"] == "1 cell is wrong."


def test_no_mistakes_yet(client):
    givens, _ = todays()
    response = check(client, givens)  # nothing filled in: nothing is wrong
    assert response.json()["data"] == {"wrongCells": [], "solved": False, "checks": 1}
    assert response.json()["message"] == "No mistakes so far. Keep going!"


def test_several_wrong_cells_and_checks_counted(client):
    givens, solution = todays()
    grid = list(givens)
    cells = empty_cells(givens)[:4]
    for index in cells:
        grid[index] = solution[index] % 9 + 1
    first = check(client, grid).json()
    assert first["data"]["wrongCells"] == cells
    assert first["message"] == "4 cells are wrong."
    assert check(client, grid).json()["data"]["checks"] == 2
    assert sudoku_today(client).json()["data"]["checks"] == 2


def test_solving_updates_score_streak_and_event(client):
    givens, solution = todays()
    check(client, givens)  # first check
    response = check(client, solution)
    assert response.status_code == 200
    assert response.json()["data"] == {"wrongCells": [], "solved": True, "checks": 2}
    assert response.json()["message"] == "Solved! You scored 95 points."

    data = sudoku_today(client).json()["data"]
    assert (data["finished"], data["solved"], data["checks"], data["score"]) == (True, True, 2, 95)
    assert data["streak"] == {"current": 1, "longest": 1}

    events = client.portal.call(lambda: ActivityEvent.find({"userId": "user-a", "type": "game_played"}).to_list())
    assert len(events) == 1
    event = events[0].data
    assert set(event) == {"kind", "solved", "score", "durationSeconds"}
    assert (event["kind"], event["solved"], event["score"]) == ("sudoku", True, 95)
    assert isinstance(event["durationSeconds"], int) and event["durationSeconds"] >= 0


def test_solved_on_first_check_scores_100(client):
    _, solution = todays()
    assert check(client, solution).json()["message"] == "Solved! You scored 100 points."


def test_word_game_and_sudoku_on_one_day_count_once_for_the_streak(client, monkeypatch):
    monkeypatch.setattr(words, "daily_word", lambda day: "crane")
    client.post("/api/v1/games/word/guess", json={"guess": "crane"}, headers=auth("a"))
    _, solution = todays()
    check(client, solution)
    assert sudoku_today(client).json()["data"]["streak"] == {"current": 1, "longest": 1}


def test_409_after_solving(client):
    givens, solution = todays()
    check(client, solution)
    response = check(client, givens)
    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "GAME_ALREADY_FINISHED",
        "message": "You've already finished today's Sudoku. Come back tomorrow for a new one."}
    assert sudoku_today(client).json()["data"]["checks"] == 1  # the refused check was not counted
    events = client.portal.call(lambda: ActivityEvent.find({"type": "game_played"}).to_list())
    assert len(events) == 1


def test_changed_givens_400(client):
    givens, solution = todays()
    grid = list(solution)
    given = next(index for index, value in enumerate(givens) if value)
    grid[given] = givens[given] % 9 + 1
    cleared = [index for index, value in enumerate(givens) if value][1]
    grid[cleared] = 0  # emptying a given is changing it too
    response = check(client, grid)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == [
        {"field": "grid", "message": "The given numbers can't be changed.", "cells": [given, cleared]}]
    assert sudoku_today(client).json()["data"]["checks"] == 0


GRID_MESSAGE = "grid must be 81 whole numbers from 0 to 9 (0 = empty), row by row."


@pytest.mark.parametrize("grid", [
    [0] * 80,
    [0] * 82,
    [0] * 80 + [10],
    [0] * 80 + [-1],
    [0] * 80 + ["5"],
    [0] * 80 + [True],
    [0] * 80 + [1.0],
    [0] * 80 + [None],
    "0" * 81,
    None,
])
def test_invalid_grid_400(client, grid):
    response = client.post("/api/v1/games/sudoku/check", json={"grid": grid}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "grid", "message": GRID_MESSAGE}]


def test_missing_grid_unknown_field_and_bad_json(client):
    response = client.post("/api/v1/games/sudoku/check", json={"board": [0] * 81}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [
        {"field": "board", "message": "Unknown field."}, {"field": "grid", "message": GRID_MESSAGE}]
    response = client.post("/api/v1/games/sudoku/check", content=b"[1, 2", headers=auth("a"))
    assert response.json()["error"]["code"] == "INVALID_JSON"


def test_validation_comes_before_409(client):
    _, solution = todays()
    check(client, solution)
    assert check(client, [0] * 80).status_code == 400


def test_check_body_is_documented(client):
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/games/sudoku/check"]["post"]
    content = operation["requestBody"]["content"]["application/json"]
    assert operation["requestBody"]["required"] is True
    assert content["schema"]["required"] == ["grid"]
    assert content["schema"]["properties"]["grid"]["items"] == {"type": "integer", "minimum": 0, "maximum": 9}
    assert len(content["example"]["grid"]) == 81


def test_games_are_per_user(client):
    _, solution = todays()
    check(client, solution, "a")
    data = sudoku_today(client, "b").json()["data"]
    assert (data["finished"], data["checks"]) == (False, 0)


def test_add_sudoku_check_refuses_a_stale_count(client):
    puzzle = client.portal.call(store.get_or_create_puzzle, "2026-12-03", "sudoku", {"puzzle": "0" * 81},
                                {"solution": "1" * 81})
    result = client.portal.call(store.start_puzzle_result, puzzle, "user-a")
    assert client.portal.call(store.add_sudoku_check, result.id, 0, None) is True
    assert client.portal.call(store.add_sudoku_check, result.id, 0, None) is False  # someone was first
    finish = {"solved": True, "score": 95, "durationSeconds": 3, "finishedAt": None}
    assert client.portal.call(store.add_sudoku_check, result.id, 1, finish) is True
    assert client.portal.call(store.add_sudoku_check, result.id, 2, None) is False  # finished
    saved = client.portal.call(store.get_puzzle_result, puzzle.id, "user-a")
    assert (saved.checks, saved.finished, saved.score) == (2, True, 95)
