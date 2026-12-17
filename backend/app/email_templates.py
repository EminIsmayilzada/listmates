"""The emails ListMates sends (issue #16): subject, HTML and plain text for each.

Simple inline-styled HTML (email apps ignore <style> blocks and CSS files), in the ListMates colours.
Everything that comes from users or the AI is escaped. Each email also has a plain-text version.
"""
from dataclasses import dataclass
from datetime import date
from html import escape

# The ListMates colours (frontend/src/index.css).
INK = "#1D2B3A"
PAGE = "#EEF3F5"
TEAL = "#1F7A8C"
TEAL_SOFT = "#DDF0F2"
LINE = "#DCE5EB"
MUTED = "#5B6B7A"
FONT = "'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


@dataclass(frozen=True)
class Email:
    subject: str
    html: str
    text: str


def month_label(month: str) -> str:
    """"2026-11" -> "November 2026" """
    year, number = (int(part) for part in month.split("-"))
    return date(year, number, 1).strftime("%B %Y")


def _button(url: str, label: str) -> str:
    return (f'<a href="{escape(url)}" style="display:inline-block;background:{TEAL};color:#ffffff;'
            f'text-decoration:none;font-weight:600;padding:12px 20px;border-radius:8px;">{escape(label)}</a>')


def _layout(title: str, body: str, settings_url: str) -> str:
    """The frame of every email: the ListMates name, a white card, and a footer about the setting."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title></head>
<body style="margin:0;padding:0;background:{PAGE};font-family:{FONT};color:{INK};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAGE};padding:24px 12px;">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;">
<tr><td style="padding:0 4px 16px;font-size:20px;font-weight:700;color:{TEAL};">ListMates</td></tr>
<tr><td style="background:#ffffff;border:1px solid {LINE};border-radius:12px;padding:28px 24px;font-size:15px;line-height:1.55;">
{body}
</td></tr>
<tr><td style="padding:16px 4px;font-size:12px;line-height:1.5;color:{MUTED};">
You get this email because email notifications are on in ListMates.
<a href="{escape(settings_url)}" style="color:{MUTED};">Turn them off in Settings</a>.
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>"""


def _text_footer(settings_url: str) -> str:
    return f"\n\n--\nYou get this email because email notifications are on in ListMates.\nTurn them off: {settings_url}\n"


# --- Nudge --------------------------------------------------------------------------------------

def nudge_email(nudger_name: str, task_text: str, list_url: str, settings_url: str,
                emoji: str | None = None) -> Email:
    """emoji: the one the sender picked (validation.NUDGE_EMOJIS); a plain nudge waves 👋."""
    subject = f"{nudger_name} nudged you {emoji + ' ' if emoji else ''}about '{task_text}'"
    body = (
        f'<p style="margin:0 0 8px;font-size:22px;font-weight:700;">{emoji or "👋"} {escape(nudger_name)} nudged you</p>'
        f'<p style="margin:0 0 20px;">They noticed you missed your daily task '
        f'<strong style="color:{TEAL};">{escape(task_text)}</strong>. There\'s still time to get it done today.</p>'
        f'<p style="margin:0;">{_button(list_url, "Open the list")}</p>'
    )
    text = (f"{nudger_name} nudged you about '{task_text}'.\n\n"
            f"You missed this daily task. There's still time to get it done today.\n\n"
            f"Open the list: {list_url}" + _text_footer(settings_url))
    return Email(subject, _layout(subject, body, settings_url), text)


# --- Monthly report -----------------------------------------------------------------------------

def _report_numbers(stats: dict) -> list[tuple[str, str, str]]:
    """(label, value, small print) for the stat tiles, the same numbers as the Report page."""
    rate = stats.get("completionRate")
    return [
        ("Tasks completed", str(stats.get("tasksCompleted", 0)), f"{stats.get('tasksMissed', 0)} missed"),
        ("Completion rate", "–" if rate is None else f"{rate}%", "completed out of completed + missed"),
        ("Best streak", str(stats.get("bestStreak", 0)), "days in a row with a completed task"),
        ("Active days", str(stats.get("activeDays", 0)), "days you completed a task"),
        ("Games played", str(stats.get("gameDaysPlayed", 0)), f"{stats.get('gamesSolved', 0)} solved"),
        ("Nudges that worked", str(stats.get("nudgedCompletedWithin24h", 0)),
         f"of {stats.get('nudgesReceived', 0)} received"),
    ]


def _stat_tiles(numbers: list[tuple[str, str, str]]) -> str:
    cells = [
        f'<td width="50%" style="padding:6px;vertical-align:top;">'
        f'<div style="background:{TEAL_SOFT};border-radius:10px;padding:14px;">'
        f'<div style="font-size:13px;color:{MUTED};">{escape(label)}</div>'
        f'<div style="font-size:26px;font-weight:700;color:{INK};">{escape(value)}</div>'
        f'<div style="font-size:12px;color:{MUTED};">{escape(note)}</div></div></td>'
        for label, value, note in numbers
    ]
    rows = "".join(f"<tr>{''.join(cells[i:i + 2])}</tr>" for i in range(0, len(cells), 2))
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 14px;">{rows}</table>'


def _html_list(title: str, sentences: list[str]) -> str:
    items = "".join(f'<li style="margin:0 0 6px;">{escape(sentence)}</li>' for sentence in sentences)
    return (f'<p style="margin:0 0 6px;font-weight:700;">{escape(title)}</p>'
            f'<ul style="margin:0 0 20px;padding-left:20px;">{items}</ul>')


def report_email(report: dict, report_url: str, settings_url: str) -> Email:
    """`report` as the API shows it (store.report_to_api): month, stats and ai (None if the AI failed)."""
    label = month_label(report["month"])
    ai = report.get("ai")
    headline = ai["headline"] if ai else f"Your {label.split()[0]} in numbers"
    numbers = _report_numbers(report["stats"])
    subject = f"Your ListMates report for {label}"

    body = [
        f'<div style="background:{INK};border-radius:10px;padding:20px;margin:0 0 20px;">'
        f'<div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:{TEAL_SOFT};">{escape(label)}</div>'
        f'<div style="font-size:24px;font-weight:700;line-height:1.25;color:#ffffff;">{escape(headline)}</div></div>',
        _stat_tiles(numbers),
    ]
    text = [subject, "", headline, ""] + [f"- {name}: {value} ({note})" for name, value, note in numbers]
    if ai:
        body.append(_html_list("What stood out", ai["observations"]))
        body.append(f'<p style="margin:0 0 20px;padding:12px 14px;border-left:4px solid {TEAL};background:{PAGE};">'
                    f'{escape(ai["comparison"])}</p>')
        body.append(_html_list("Tips for next month", ai["tips"]))
        text += ["", "What stood out:"] + [f"- {s}" for s in ai["observations"]]
        text += ["", ai["comparison"], "", "Tips for next month:"] + [f"- {tip}" for tip in ai["tips"]]
    body.append(f'<p style="margin:0;">{_button(report_url, "See the full report")}</p>')
    text += ["", f"See the full report: {report_url}"]
    return Email(subject, _layout(subject, "\n".join(body), settings_url), "\n".join(text) + _text_footer(settings_url))
