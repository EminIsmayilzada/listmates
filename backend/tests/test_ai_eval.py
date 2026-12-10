"""The summary maths of scripts/ai_eval.py. The script itself calls the real AI and never runs in pytest."""
import importlib.util
from datetime import datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ai_eval.py"
spec = importlib.util.spec_from_file_location("ai_eval", SCRIPT)
ai_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ai_eval)  # only definitions: main() runs only as a script


def result(ok=True, seconds=1.0, steps=None, failure=None, language_ok=None) -> dict:
    found = {"ok": ok, "seconds": seconds}
    if steps is not None:
        found["steps"] = steps
    if failure is not None:
        found["failure"] = failure
    if language_ok is not None:
        found["language_ok"] = language_ok
    return found


def test_percentile_is_nearest_rank():
    values = [float(number) for number in range(1, 21)]  # 1..20
    assert ai_eval.percentile(values, 95) == 19.0  # rank ceil(0.95 * 20) = 19
    assert ai_eval.percentile(values, 50) == 10.0
    assert ai_eval.percentile(values, 100) == 20.0
    assert ai_eval.percentile([3.0, 1.0, 2.0], 95) == 3.0  # unsorted input; rank ceil(2.85) = 3
    assert ai_eval.percentile([7.5], 95) == 7.5
    assert ai_eval.percentile([4.0, 1.0], 0) == 1.0  # never below the first value
    assert ai_eval.percentile([], 95) is None


def test_summarize_rates_times_and_steps():
    results = [
        result(seconds=1.0, steps=4, language_ok=True),
        result(seconds=2.0, steps=5, language_ok=True),
        result(seconds=3.0, steps=6, language_ok=False),
        result(ok=False, seconds=20.0, failure="no answer"),
        result(ok=False, seconds=4.0, failure="unusable answer"),
    ]
    summary = ai_eval.summarize(results)
    assert summary["calls"] == 5
    assert summary["valid"] == 3
    assert summary["valid_rate"] == pytest.approx(0.6)
    assert summary["fallback_rate"] == pytest.approx(0.4)
    assert (summary["no_answer"], summary["unusable"]) == (1, 1)
    assert summary["median_seconds"] == 3.0  # failed calls are timed too: 1, 2, 3, 4, 20
    assert summary["p95_seconds"] == 20.0  # rank ceil(4.75) = 5
    assert summary["average_steps"] == pytest.approx(5.0)  # valid answers only
    assert summary["language_rate"] == pytest.approx(2 / 3)


def test_summarize_even_count_median_and_reports_without_steps():
    summary = ai_eval.summarize([result(seconds=1.0), result(seconds=4.0)])
    assert summary["median_seconds"] == 2.5
    assert summary["average_steps"] is None  # reports have no steps
    assert summary["language_rate"] is None
    assert summary["valid_rate"] == 1.0 and summary["fallback_rate"] == 0.0


def test_summarize_nothing():
    summary = ai_eval.summarize([])
    assert summary["calls"] == 0
    assert summary["valid_rate"] is None and summary["fallback_rate"] is None
    assert summary["median_seconds"] is None and summary["p95_seconds"] is None


def test_summarize_all_failed():
    summary = ai_eval.summarize([result(ok=False, seconds=20.0, failure="no answer")] * 3)
    assert summary["valid_rate"] == 0.0 and summary["fallback_rate"] == 1.0
    assert summary["average_steps"] is None
    assert summary["median_seconds"] == 20.0


# --- The language check ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, language", [
    # T17 in the first evaluation: Turkish, not Azerbaijani (no ə; "ve", "çizelgesini", "oluştur")
    ("Planı ve zaman çizelgesini oluştur · Konu hakkında gerekli kaynakları araştır", "tr"),
    ("Gözden geçir · Son kontrol sonrası işi teslim et", "tr"),  # Turkic letters, no ə
    ("Mövzunu araşdır və əsas məqamları qeyd et · Slaydları dizayn et", "az"),
    ("Siyahıya al mövzuları və prioritetləşdir", "az"),
    ("Mövzunu seç ve plan yaz", "tr"),  # a Turkish word wins even with Turkic letters
    ("Təqdimatı hazırla ve məşq et", "tr"),  # ə, but the Turkish "ve" instead of "və"
    ("İçin hazırla", "tr"),  # dotted capital İ at the start of a sentence
    ("Составить план изучения тем", "ru"),
    ("Update your résumé · Follow up with thank‑you emails", "en"),
    ("Drink at least 8 glasses of water", "en"),
])
def test_language_of(text, language):
    assert ai_eval.language_of(text) == language


# --- Numbers not in the stats -----------------------------------------------------------------------

STRONG = {  # R1 in scripts/ai_eval_tasks.json
    "month": "2026-11", "tasksCreated": 48, "tasksCompleted": 41, "tasksMissed": 4, "completionRate": 91,
    "activeDays": 24, "bestStreak": 9, "completedByWeekday": [8, 7, 6, 7, 5, 3, 5], "bestWeekday": "Monday",
    "bestHour": 20, "nudgesReceived": 2, "nudgedCompletedWithin24h": 2, "gameDaysPlayed": 18, "gamesSolved": 15,
    "previous": {"month": "2026-10", "tasksCreated": 35, "tasksCompleted": 27, "tasksMissed": 8, "completionRate": 77,
                 "activeDays": 17, "bestStreak": 5, "bestWeekday": "Tuesday", "bestHour": 21, "nudgesReceived": 4,
                 "nudgedCompletedWithin24h": 2, "gameDaysPlayed": 10, "gamesSolved": 7},
}


def flags(*sentences, stats=STRONG) -> list[str]:
    answer = {"headline": sentences[0], "observations": list(sentences[1:])}
    return [flag["number"] for flag in ai_eval.unknown_numbers(answer, stats)]


def test_numbers_that_follow_from_the_stats_are_not_flagged():
    assert flags(
        "Strong November 2026: 41 tasks done, 91% completion",
        "You were most productive at 20:00, or 8 PM; in October it was 21:00 (9 pm).",
        "Both nudges were followed by a completed task within 24 hours, a 100% success rate.",  # 2 of 2
        "Your completion rate rose 14 points, from 77% to 91%, and you finished 14 more tasks, up 52%.",
        "You were active on 24 of 30 days (80%) and averaged 1.7 tasks per active day.",
        "You solved 15 of 18 games (83%) and kept a 9-day streak, 9‑day with a non-breaking hyphen.",
        "Mondays brought 8 completions; you missed 4 of 45 due tasks (9%).",
    ) == []


def test_invented_numbers_are_flagged_with_the_words_around_them():
    answer = {
        "headline": "You finished 50 tasks in November",
        "observations": ["Your best hour was 22:30, and your rate grew by 12%.",
                         "Try to complete 33 tasks next week."],
    }
    found = ai_eval.unknown_numbers(answer, STRONG)
    assert [flag["number"] for flag in found] == ["50", "22:30", "12%", "33"]
    assert found[0]["context"] == "You finished 50 tasks in November"
    assert found[1]["context"] == "Your best hour was 22:30, and your rate…"
    assert found[3]["context"] == "Try to complete 33 tasks next week."


def test_a_plain_24_must_be_24_hours():
    stats = {**STRONG, "activeDays": 20}  # so 24 is no value of the stats
    assert flags("Do 24 tasks a week.", stats=stats) == ["24"]
    assert flags("Done within 24 hours.", stats=stats) == []
    assert flags("Nudge-ları 24 saat ərzində cavablayın.", "В течение 24 часов.", stats=stats) == []


def test_a_time_must_be_a_best_hour():
    assert flags("Your peak was 18:00, or 6 PM.") == ["18:00", "6 PM"]
    assert flags("Your peak was 8 p.m. and 9 pm.") == []
    assert flags("Your peak was 20:15.") == ["20:15"]


def test_old_false_positives_are_gone():
    """The first evaluation flagged "00" (from "20:00") and "24" (from "within 24 hours")."""
    assert flags("Most tasks were done around 20:00.", "Nudged tasks were completed within 24 hours.",
                 "Within 24h of a nudge you acted, every 24-hour window counted.") == []


# --- The table writer -------------------------------------------------------------------------------

def test_table_row_is_always_one_line():
    row = ai_eval.table_row("R2", "Weak | month", "", "line\nbreak\r\nand separator", None and "x")
    assert "\n" not in row and "\r" not in row and " " not in row
    assert row == "| R2 | Weak \\| month | – | line break and separator | – |"


def report_result(number: int, headline: str, notes: str = "") -> dict:
    answer = {"headline": headline, "observations": ["One.", "Two.", "Three."], "comparison": "Same.",
              "tips": ["A.", "B.", "C."]}
    return {"id": f"R{number}", "label": f"Fixture {number}", "ok": True, "seconds": 1.5, "headline": headline,
            "answer": answer, "unknown_numbers": [], "reason": notes}


def test_every_report_row_is_on_its_own_line():
    reports = [report_result(1, "Strong month"), report_result(2, "Weak\nmonth"), report_result(3, "Quiet month"),
               report_result(4, "Games | only", notes="checked"), report_result(5, "Steady\r\nmonth")]
    reports.append({"id": "R6", "label": "Failed", "ok": False, "seconds": 20.0, "failure": "no answer", "reason": ""})
    markdown = ai_eval.render("groq", "test-model", datetime(2026, 12, 10, 19, 0), 2, [], reports)
    rows = [line for line in markdown.splitlines() if line.startswith("| R")]
    assert [row.split(" | ")[0] for row in rows] == ["| R1", "| R2", "| R3", "| R4", "| R5", "| R6"]
    assert all(row.endswith(" |") and row.count(" | ") == 6 for row in rows)  # 7 cells, nothing cut
    assert rows[1].endswith("| none | – |")  # an empty Notes cell is "–", not blank
    assert " " not in markdown and "\r" not in markdown
    assert markdown.endswith("\n") and not markdown.endswith("\n\n")


# --- The prompts --------------------------------------------------------------------------------------

def test_prompts_ask_for_azerbaijani_not_turkish():
    from app.reports import SYSTEM_PROMPT
    from app.routes.ai import STEPS_SYSTEM_PROMPT
    assert "Azerbaijani tasks must be answered in Azerbaijani" in STEPS_SYSTEM_PROMPT
    assert "never in Turkish" in STEPS_SYSTEM_PROMPT
    assert "write Azerbaijani" in SYSTEM_PROMPT and "Turkish" in SYSTEM_PROMPT
    # The report's input is numbers only, so it must stay English: an Azerbaijani hint alone made the
    # model write three of the five evaluation reports in Azerbaijani.
    assert "Write in English." in SYSTEM_PROMPT
