"""The Daily Word: one 5-letter word a day (Baku time), the same for everyone.

data/answers.txt holds the possible answers (common, family-friendly words); data/allowed.txt
holds every word a player may guess, answers included. Both are loaded once, at import.
"""
import random
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from app.config import TIMEZONE

DATA_DIR = Path(__file__).parent / "data"
WORD_LENGTH = 5
MAX_GUESSES = 6
FIRST_DAY = date(2026, 1, 1)  # day 0 of the answer order
SHUFFLE_SEED = "listmates-words"

LetterResult = Literal["correct", "present", "absent"]


def _load(name: str) -> frozenset[str]:
    text = (DATA_DIR / name).read_text(encoding="utf-8")
    return frozenset(line.strip().lower() for line in text.splitlines() if line.strip())


ANSWERS = _load("answers.txt")
ALLOWED = _load("allowed.txt") | ANSWERS  # every answer can always be guessed

# Sorted first, so the order does not depend on how the set happens to iterate.
_ORDER = sorted(ANSWERS)
random.Random(SHUFFLE_SEED).shuffle(_ORDER)


def today_in_baku() -> date:
    """Today's date in Baku. The tests replace it to pretend it is another day."""
    return datetime.now(TIMEZONE).date()


def daily_word(day: date) -> str:
    """The answer for `day`: the same for every player, a different one each day until the list repeats."""
    return _ORDER[(day - FIRST_DAY).days % len(_ORDER)]


def is_allowed(word: str) -> bool:
    return word in ALLOWED


def score_guess(guess: str, answer: str) -> list[LetterResult]:
    """Colour each letter of `guess`: "correct" (right place), "present" (elsewhere in the answer)
    or "absent".

    Repeated letters follow the usual rule: exact matches are counted first, then a letter is
    "present" only as many times as it is still left over in the answer. For the answer "crane",
    the guess "eerie" gives absent, absent, present, absent, correct: the answer's only e is
    used by the exact match, so the other two e's are absent.
    """
    result: list[LetterResult] = ["absent"] * len(guess)
    left = Counter()
    for index, (letter, wanted) in enumerate(zip(guess, answer)):
        if letter == wanted:
            result[index] = "correct"
        else:
            left[wanted] += 1
    for index, letter in enumerate(guess):
        if result[index] != "correct" and left[letter] > 0:
            result[index] = "present"
            left[letter] -= 1
    return result
