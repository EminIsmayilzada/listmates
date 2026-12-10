"""Measure the AI features with the real provider: python scripts/ai_eval.py (run from backend/).

Uses AI_PROVIDER, its API key and AI_MODEL from backend/.env, and the same code path as the app:
- Break into steps: ai.ask_json(STEPS_SYSTEM_PROMPT, task, max_tokens=STEPS_MAX_TOKENS), then
  clean_steps(), exactly as app/routes/ai.py does, for the 30 tasks in scripts/ai_eval_tasks.json.
- Monthly report: ai.ask_json(SYSTEM_PROMPT, stats as JSON, max_tokens=REPORT_MAX_TOKENS), then
  clean_ai_answer(), exactly as app/reports.py does, for the 5 stats fixtures in the same file.

One call at a time with a 2 s pause (Groq's free limits). Each call is recorded as valid or not (with
the reason) and timed. The summary is printed and written to docs/ai_evaluation.md.

Only made-up tasks and numbers are sent, never anyone's data. Never run in pytest (it calls the real
AI); tests/test_ai_eval.py checks the summary maths only. The API key is never printed.

    python scripts/ai_eval.py                 # everything, writes docs/ai_evaluation.md
    python scripts/ai_eval.py --pause 5       # slower, if the provider answers 429
    python scripts/ai_eval.py --output -      # print only, write no file
    python scripts/ai_eval.py --only reports  # just the 5 reports, printed (no file unless --output)
"""
import argparse
import asyncio
import calendar
import json
import math
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # so "app" can be imported when run as a script

from app import ai  # noqa: E402
from app.config import TIMEZONE, settings  # noqa: E402
from app.reports import REPORT_MAX_TOKENS, SYSTEM_PROMPT, clean_ai_answer  # noqa: E402
from app.routes.ai import STEPS_MAX_TOKENS, STEPS_SYSTEM_PROMPT, clean_steps  # noqa: E402

INPUTS = Path(__file__).resolve().parent / "ai_eval_tasks.json"
OUTPUT = BACKEND.parent / "docs" / "ai_evaluation.md"
PAUSE_SECONDS = 2.0

CYRILLIC = re.compile(r"[\u0400-\u04FF]")
AZERBAIJANI_ONLY = re.compile(r"[əƏ]")  # Turkish has every other Azerbaijani letter, but not ə
TURKIC_LETTERS = re.compile(r"[ğĞıİöÖüÜşŞçÇ]")  # Azerbaijani and Turkish share these; English has none
# Common Turkish words whose Azerbaijani form differs (və, üçün, ilə, kimi, deyil, şəkildə, ...).
TURKISH_ONLY_WORDS = {"ve", "için", "ile", "veya", "gibi", "değil", "şekilde", "olarak", "hakkında",
                      "gerekli", "taslak", "oluştur", "gözden", "çizelgesi"}
WORD = re.compile(r"[^\W\d_]+")
LANGUAGE_NAMES = {"en": "English", "az": "Azerbaijani", "ru": "Russian", "tr": "Turkish"}

# A number in the AI's text: a time ("20:00", "8 PM"), a percentage ("91%"), or a plain number.
NUMBER = re.compile(r"(?<![\d.,:])(?:(?P<hour>\d{1,2}):(?P<minute>\d{2})(?:\s?(?P<half>[ap]\.?m\b))?"
                    r"|(?P<value>\d+(?:[.,]\d+)?)(?:\s?(?P<percent>%)|\s?(?P<ampm>[ap]\.?m\b))?)(?![\d])",
                    re.IGNORECASE)
LINE_BREAKS = re.compile(r"[\r\n\u000b\u000c\u0085\u2028\u2029]+")  # each would end a table row


# --- The summary maths (tested in tests/test_ai_eval.py) ------------------------------------------

def percentile(values: list[float], percent: float) -> float | None:
    """Nearest-rank percentile: the smallest value with at least `percent`% of the values at or
    below it. None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(math.ceil(percent / 100 * len(ordered)), 1)
    return ordered[rank - 1]


def summarize(results: list[dict]) -> dict:
    """Totals for a list of results ({ok, seconds, failure?, steps?, language_ok?}).

    valid_rate: answers the app could use. fallback_rate: the rest, where the app falls back (Break
    into steps shows "AI isn't available"; a report is saved with its stats only). Response times
    cover every call, failed ones too: the user waited for those as well.
    """
    calls = len(results)
    valid = [result for result in results if result["ok"]]
    times = [result["seconds"] for result in results]
    step_counts = [result["steps"] for result in valid if result.get("steps") is not None]
    language_checks = [result["language_ok"] for result in valid if result.get("language_ok") is not None]
    return {
        "calls": calls,
        "valid": len(valid),
        "valid_rate": len(valid) / calls if calls else None,
        "fallback_rate": (calls - len(valid)) / calls if calls else None,
        "no_answer": sum(1 for result in results if result.get("failure") == "no answer"),
        "unusable": sum(1 for result in results if result.get("failure") == "unusable answer"),
        "median_seconds": statistics.median(times) if times else None,
        "p95_seconds": percentile(times, 95),
        "average_steps": statistics.mean(step_counts) if step_counts else None,
        "language_rate": sum(language_checks) / len(language_checks) if language_checks else None,
    }


# --- Checks beyond the app's own (reported, never counted as failures) ---------------------------

def language_of(text: str) -> str:
    """en, az, ru or tr. Azerbaijani needs the letter ə, which Turkish doesn't have; Azerbaijani
    and Turkish letters (ğ ı ö ü ş ç) without ə, or Turkish-only words, are Turkish."""
    if CYRILLIC.search(text):
        return "ru"
    words = set(WORD.findall(text.replace("İ", "i").replace("I", "ı").casefold()))
    if words & TURKISH_ONLY_WORDS:
        return "tr"
    if AZERBAIJANI_ONLY.search(text):
        return "az"
    if TURKIC_LETTERS.search(text):
        return "tr"
    return "en"


def _months(stats: dict) -> list[dict]:
    return [month for month in (stats, stats.get("previous") or {}) if month]


def _round(value: float) -> int:
    return math.floor(value + 0.5)


def _text(number: float) -> str:
    return f"{number:g}"


def allowed_values(stats: dict) -> set[str]:
    """Plain numbers the report may say: every value in the stats, each change from the previous
    month, the month's year, month number and length, the number of due tasks (completed + missed),
    and averages per day. ("24" in "within 24 hours", from nudgedCompletedWithin24h, is allowed in
    unknown_numbers.)"""
    allowed: set[str] = set()
    previous = stats.get("previous") or {}
    for month in _months(stats):
        for key, value in month.items():
            if isinstance(value, bool) or value is None:
                continue
            if isinstance(value, (int, float)):
                allowed.add(_text(value))
            elif isinstance(value, list):
                allowed |= {_text(entry) for entry in value if isinstance(entry, (int, float))}
            elif key == "month":
                year, number = (int(part) for part in value.split("-"))
                allowed |= {str(year), str(number), f"{number:02d}", str(calendar.monthrange(year, number)[1])}
        completed, missed, days = (month.get(key) for key in ("tasksCompleted", "tasksMissed", "activeDays"))
        if isinstance(completed, int) and isinstance(missed, int):
            allowed.add(str(completed + missed))  # the tasks that were due: "4 of 45 due tasks"
        if isinstance(completed, int) and isinstance(days, int) and days:
            allowed |= {_text(round(completed / days, 1)), str(_round(completed / days))}
    for key, current in stats.items():
        before = previous.get(key)
        if isinstance(current, (int, float)) and isinstance(before, (int, float)) and not isinstance(current, bool):
            allowed.add(_text(abs(current - before)))
    return allowed


def allowed_percentages(stats: dict) -> set[str]:
    """Percentages the report may say: the completion rates and their change in points, the shares
    that follow from the stats (completed of created, missed of due, nudges followed, games solved,
    active days of the month) and the relative change of any number from the previous month."""
    allowed: set[str] = set()
    previous = stats.get("previous") or {}
    for month in _months(stats):
        if isinstance(month.get("completionRate"), int):
            allowed.add(str(month["completionRate"]))
        created, completed, missed = (month.get(key) for key in ("tasksCreated", "tasksCompleted", "tasksMissed"))
        days_in_month = None
        if isinstance(month.get("month"), str):
            year, number = (int(part) for part in month["month"].split("-"))
            days_in_month = calendar.monthrange(year, number)[1]
        pairs = [(completed, created), (missed, (completed or 0) + (missed or 0)), (completed, (completed or 0) + (missed or 0)),
                 (month.get("nudgedCompletedWithin24h"), month.get("nudgesReceived")),
                 (month.get("gamesSolved"), month.get("gameDaysPlayed")),
                 (month.get("activeDays"), days_in_month), (month.get("gameDaysPlayed"), days_in_month)]
        for part, whole in pairs:
            if isinstance(part, int) and isinstance(whole, int) and whole:
                allowed.add(str(_round(100 * part / whole)))
    for key, current in stats.items():
        before = previous.get(key)
        if isinstance(current, (int, float)) and isinstance(before, (int, float)) and not isinstance(current, bool):
            if key == "completionRate":
                allowed.add(_text(abs(current - before)))  # "up 14%" for a rate that went from 77 to 91
            if before:
                allowed.add(str(_round(abs(100 * (current - before) / before))))
    return allowed


def allowed_hours(stats: dict) -> set[int]:
    return {month["bestHour"] for month in _months(stats) if isinstance(month.get("bestHour"), int)}


def _context(text: str, start: int, end: int, words: int = 4) -> str:
    """The flagged number with up to `words` words on each side."""
    before = text[:start].split()[-words:]
    after = text[end:].split()[:words]
    head = "…" if len(text[:start].split()) > words else ""
    tail = "…" if len(text[end:].split()) > words else ""
    joined_before = " ".join(before) + (" " if before and text[start - 1:start].isspace() else "")
    joined_after = (" " if after and text[end:end + 1].isspace() else "") + " ".join(after)
    return f"{head}{joined_before}{text[start:end]}{joined_after}{tail}"


def _sentences(answer: dict) -> list[str]:
    found = []
    for value in answer.values():
        found += value if isinstance(value, list) else [value]
    return [sentence for sentence in found if isinstance(sentence, str)]


def unknown_numbers(answer: dict, stats: dict) -> list[dict]:
    """Numbers in the AI's text that don't follow from the stats, each {number, context} with the
    words around it: a hint for a person to check, since the AI must never invent numbers
    (CLAUDE.md). A time must be a best hour ("20:00", "8 PM"); a percentage must be a rate or share
    the stats give; any other number must be a value, a change from last month, the date, or a
    per-day average."""
    values, percentages, hours = allowed_values(stats), allowed_percentages(stats), allowed_hours(stats)
    flagged = []
    for sentence in _sentences(answer):
        for match in NUMBER.finditer(sentence):
            if match["hour"] is not None:
                hour = int(match["hour"]) % 24
                if match["half"] and match["half"][0].lower() == "p" and hour < 12:
                    hour += 12
                ok = match["minute"] == "00" and (hour in hours or (not match["half"] and hour + 12 in hours))
            elif match["percent"]:
                ok = match["value"].replace(",", ".") in percentages
            elif match["ampm"]:
                hour = int(float(match["value"].replace(",", "."))) % 12 + (12 if match["ampm"][0].lower() == "p" else 0)
                ok = hour in hours
            else:
                number = match["value"].replace(",", ".")
                # "24 hours", "24h", "24-hour", "24 saat" (Azerbaijani), "24 часа" (Russian)
                hours_follow = re.match(r"[\s\u2011-]*(?:h|saat|час)", sentence[match.end():], re.IGNORECASE)
                ok = number in values or (number == "24" and hours_follow is not None)
            if not ok:
                flagged.append({"number": match[0].strip(), "context": _context(sentence, *match.span())})
    return flagged


# --- Running the calls ----------------------------------------------------------------------------

async def run_task(task: dict) -> dict:
    started = time.perf_counter()
    try:
        answer = await ai.ask_json(STEPS_SYSTEM_PROMPT, task["text"], max_tokens=STEPS_MAX_TOKENS)
    except ai.AiError as error:
        return {**task, "ok": False, "seconds": time.perf_counter() - started, "failure": "no answer",
                "reason": str(error)}
    seconds = time.perf_counter() - started
    try:
        steps = clean_steps(answer)
    except ai.AiError as error:
        return {**task, "ok": False, "seconds": seconds, "failure": "unusable answer", "reason": str(error)}
    language = language_of(" ".join(steps))
    wrong = (f"steps look {LANGUAGE_NAMES[language]}, task is {LANGUAGE_NAMES[task['language']]}"
             + (" (no ə)" if task["language"] == "az" and language == "tr" else ""))
    return {**task, "ok": True, "seconds": seconds, "steps": len(steps), "step_texts": steps,
            "language_ok": language == task["language"], "reason": "" if language == task["language"] else wrong}


async def run_report(fixture: dict) -> dict:
    started = time.perf_counter()
    try:
        answer = await ai.ask_json(SYSTEM_PROMPT, json.dumps(fixture["stats"], ensure_ascii=False),
                                   max_tokens=REPORT_MAX_TOKENS)
    except ai.AiError as error:
        return {**fixture, "ok": False, "seconds": time.perf_counter() - started, "failure": "no answer",
                "reason": str(error)}
    seconds = time.perf_counter() - started
    try:
        cleaned = clean_ai_answer(answer)
    except ai.AiError as error:
        return {**fixture, "ok": False, "seconds": seconds, "failure": "unusable answer", "reason": str(error)}
    return {**fixture, "ok": True, "seconds": seconds, "headline": cleaned["headline"], "answer": cleaned,
            "unknown_numbers": unknown_numbers(cleaned, fixture["stats"]), "reason": ""}


async def run_all(tasks: list[dict], reports: list[dict], pause: float) -> tuple[list[dict], list[dict]]:
    task_results, report_results = [], []
    jobs = [("task", task) for task in tasks] + [("report", report) for report in reports]
    for number, (kind, item) in enumerate(jobs, start=1):
        if number > 1:
            await asyncio.sleep(pause)
        result = await (run_task(item) if kind == "task" else run_report(item))
        (task_results if kind == "task" else report_results).append(result)
        status = "valid" if result["ok"] else f"FAILED ({result['failure']}: {result['reason']})"
        print(f"[{number}/{len(jobs)}] {item['id']} {result['seconds']:.2f} s {status}", flush=True)
    return task_results, report_results


# --- The report -----------------------------------------------------------------------------------

def _one_line(text) -> str:
    """The text on one line: any line break (also \\r, U+2028, ...) becomes a space."""
    return LINE_BREAKS.sub(" ", str(text)).strip()


def _cell(text) -> str:
    """A table cell: one line, | escaped, and never empty (None and "" become "–")."""
    return _one_line("" if text is None else text).replace("|", "\\|") or "–"


def table_row(*cells) -> str:
    """One Markdown table row on one line, whatever the cells hold (empty, line breaks, |)."""
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _flags(result: dict) -> str:
    if not result["ok"]:
        return "–"
    return "; ".join(f"{flag['number']} (“{flag['context']}”)" for flag in result["unknown_numbers"]) or "none"


def _rate(value: float | None) -> str:
    return "–" if value is None else f"{value:.0%}"


def _seconds(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f} s"


def render(provider: str, model: str, when: datetime, pause: float,
           task_results: list[dict], report_results: list[dict]) -> str:
    steps, reports, both = summarize(task_results), summarize(report_results), summarize(task_results + report_results)

    def row(label: str, pick) -> str:
        return f"| {label} | {pick(steps)} | {pick(reports)} | {pick(both)} |"

    lines = [
        "# AI evaluation",
        "",
        "Measured with `python scripts/ai_eval.py` (from `backend/`), against the real AI provider, through",
        "the same code as the app. Run it again after changing a prompt, the model or the provider.",
        "",
        f"- **Date:** {when:%Y-%m-%d %H:%M} (Baku)",
        f"- **Provider:** {provider}",
        f"- **Model:** {model}",
        f"- **Timeout per call:** {settings.AI_TIMEOUT_SECONDS:g} s; one call at a time, {pause:g} s apart",
        f"- **Inputs:** {len(task_results)} tasks and {len(report_results)} monthly stats fixtures from "
        "`backend/scripts/ai_eval_tasks.json`",
        "",
        "## Summary",
        "",
        "| | Break into steps | Monthly report | All |",
        "|---|---|---|---|",
        row("Calls", lambda s: s["calls"]),
        row("Valid answers", lambda s: f"{s['valid']} ({_rate(s['valid_rate'])})"),
        row("Fallbacks", lambda s: f"{s['calls'] - s['valid']} ({_rate(s['fallback_rate'])})"),
        row("of which: no answer", lambda s: s["no_answer"]),
        row("of which: unusable answer", lambda s: s["unusable"]),
        row("Median response time", lambda s: _seconds(s["median_seconds"])),
        row("95th percentile response time", lambda s: _seconds(s["p95_seconds"])),
        row("Average number of steps", lambda s: "–" if s["average_steps"] is None else f"{s['average_steps']:.1f}"),
        row("Steps in the task's language", lambda s: _rate(s["language_rate"])),
        "",
        "## How it is measured",
        "",
        "- **Valid answer:** the AI answered and the app's own check accepted it: `clean_steps()` for",
        "  Break into steps (3 to 7 steps), `clean_ai_answer()` for the report (headline, 3 observations,",
        "  comparison, 3 tips).",
        "- **Fallback:** every other call. Break into steps then shows \"The AI helper isn't available\"",
        "  (503 `AI_UNAVAILABLE`); a monthly report is saved with its statistics only. *No answer* is a",
        "  timeout, an HTTP error or invalid JSON; *unusable answer* is JSON in the wrong shape.",
        "- **Response time:** from sending the request to the parsed answer, for every call, failed ones",
        "  too. The 95th percentile is the nearest-rank value.",
        "- **Steps in the task's language:** a rough check on valid answers: Cyrillic means Russian;",
        "  Azerbaijani needs the letter `ə`, which Turkish doesn't have, so `ğ ı ö ü ş ç` without `ə`, or",
        "  Turkish-only words such as *ve*, *için*, *ile*, mean Turkish; anything else is English. It is",
        "  reported, not counted as a failure.",
        "- **Numbers not in the stats:** numbers in a report that don't follow from its stats, shown with",
        "  the words around them. A time must be a best hour (`20:00`, `8 PM`); a percentage must be a",
        "  completion rate, a share the stats give (e.g. games solved of days played) or a change from",
        "  last month; any other number must be a value, a change from last month, the month's date or",
        "  length, a per-day average, or the 24 of \"within 24 hours\". A hint for a person to check (the",
        "  AI must never invent numbers), not counted as a failure. The full report texts are at the end.",
        "",
        "## Break into steps",
        "",
        "| # | Kind | Lang | Task | Result | Time | Steps | Notes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for result in task_results:
        notes = result["reason"] if not result["ok"] else " · ".join(result["step_texts"])
        if result["ok"] and not result["language_ok"]:
            notes = f"**{result['reason']}.** {notes}"
        lines.append(table_row(result["id"], result["kind"], result["language"], result["text"],
                               "valid" if result["ok"] else "fallback", f"{result['seconds']:.2f} s",
                               result.get("steps", "–"), notes))
    lines += [
        "",
        "## Monthly reports",
        "",
        "| # | Stats fixture | Result | Time | Headline | Numbers not in the stats | Notes |",
        "|---|---|---|---|---|---|---|",
    ]
    for result in report_results:
        lines.append(table_row(result["id"], result["label"], "valid" if result["ok"] else "fallback",
                               f"{result['seconds']:.2f} s", result.get("headline", "–"), _flags(result),
                               result["reason"]))
    texts = [result for result in report_results if result["ok"]]
    if texts:
        lines += ["", "### Report texts", "", "What the AI wrote for each stats fixture, to check the flags above.", ""]
    for result in texts:
        answer = result["answer"]
        lines += [f"**{result['id']}: {_one_line(answer['headline'])}**", ""]
        lines += [f"- {_one_line(sentence)}" for sentence in answer["observations"]]
        lines += [f"- *Compared with last month:* {_one_line(answer['comparison'])}"]
        lines += [f"- *Tip:* {_one_line(tip)}" for tip in answer["tips"]]
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/ai_eval.py",
                                     description="Measure Break into steps and the monthly report with the real AI.")
    parser.add_argument("--pause", type=float, default=PAUSE_SECONDS, help="seconds between calls (default 2)")
    parser.add_argument("--only", choices=["tasks", "reports"], help="run only the tasks or only the reports")
    parser.add_argument("--output", help=f"the Markdown file to write, or - for none (default: {OUTPUT.name} "
                                         "in docs/; with --only, none, so a partial run never replaces it)")
    args = parser.parse_args(argv)
    output = args.output or ("-" if args.only else str(OUTPUT))
    if hasattr(sys.stdout, "reconfigure"):  # Azerbaijani and Russian text on a Windows console (cp1252)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        provider, _, model, _ = ai._provider()  # the key is checked here and never printed
    except ai.AiError as error:
        print(f"Cannot run: {error}", file=sys.stderr)
        return 1
    inputs = json.loads(INPUTS.read_text(encoding="utf-8"))
    if args.only == "tasks":
        inputs["reports"] = []
    elif args.only == "reports":
        inputs["tasks"] = []
    print(f"Evaluating {provider} ({model}): {len(inputs['tasks'])} tasks, {len(inputs['reports'])} reports, "
          f"{args.pause:g} s apart.")
    task_results, report_results = asyncio.run(run_all(inputs["tasks"], inputs["reports"], args.pause))

    markdown = render(provider, model, datetime.now(TIMEZONE), args.pause, task_results, report_results)
    if output != "-":  # first, so a console problem can never lose the results
        Path(output).write_text(markdown, encoding="utf-8", newline="\n")
    print()
    print(markdown)
    if output != "-":
        print(f"Written to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
