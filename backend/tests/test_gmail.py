"""Emails with the Gmail API (issue #16): app/gmail.py, app/emails.py, app/email_templates.py,
the nudge email, the monthly report email and POST /reports/{month}/email.

Google is faked with an httpx2 MockTransport (FakeGmail): no internet, no real tokens.
"""
import asyncio
import base64
import email
import email.policy
import importlib.util
import logging
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest
from conftest import auth

from app import ai, dates, email_templates, gmail, google_api, metrics, store
from app.config import TIMEZONE, settings
from app.google_oauth import TOKEN_URL
from app.models import ActivityEvent, Follow, Notification, TodoList, User
from app.reports import generate_all_reports

SENDER = "listmates.sender@gmail.com"
REPORT = {
    "month": "2026-11",
    "stats": {"tasksCompleted": 12, "tasksMissed": 3, "completionRate": 80, "bestStreak": 5, "activeDays": 9,
              "gameDaysPlayed": 4, "gamesSolved": 3, "nudgesReceived": 2, "nudgedCompletedWithin24h": 1},
    "ai": {"headline": "A steady November", "observations": ["You did 12 tasks.", "Mondays were best.",
                                                             "Streak of 5 <wow>."],
           "comparison": "Better than October.", "tips": ["Plan the night before.", "Start small.", "Keep going."]},
}


class FakeGmail:
    """Google's token endpoint and Gmail's send endpoint. `sent` holds each parsed email."""

    def __init__(self):
        self.token_status, self.token_body = 200, {"access_token": "sender-access", "expires_in": 3599}
        self.send_status = 200
        self.token_forms: list[dict] = []
        self.send_requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == TOKEN_URL:
            self.token_forms.append({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
            return httpx2.Response(self.token_status, json=self.token_body)
        assert str(request.url) == gmail.SEND_URL
        self.send_requests.append(request)
        if self.send_status != 200:
            return httpx2.Response(self.send_status, json={"error": {"code": self.send_status,
                                                                      "status": "UNAVAILABLE"}})
        return httpx2.Response(200, json={"id": "msg1", "threadId": "t1", "labelIds": ["SENT"]})

    @property
    def sent(self) -> list[email.message.EmailMessage]:
        return [parse_raw(httpx2.Response(200, content=r.content).json()["raw"]) for r in self.send_requests]


def parse_raw(raw: str) -> email.message.EmailMessage:
    return email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)


def parts(message) -> dict[str, str]:
    """{"plain": text, "html": html} of a multipart/alternative email."""
    return {part.get_content_subtype(): part.get_content() for part in message.iter_parts()}


@pytest.fixture
def fake_gmail(monkeypatch) -> FakeGmail:
    """Gmail fully set up, talking to FakeGmail."""
    fake = FakeGmail()
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "GMAIL_SENDER_REFRESH_TOKEN", "sender-refresh")
    monkeypatch.setattr(settings, "GMAIL_SENDER_EMAIL", SENDER)
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://listmates.test/")
    monkeypatch.setattr(gmail, "_warned_not_configured", False)
    metrics.reset()
    yield fake
    metrics.reset()


def send(**overrides) -> bool:
    fields = {"to": "leyla@example.com", "subject": "Hello", "html": "<p>Hi</p>", "text": "Hi", **overrides}
    return asyncio.run(gmail.send_email(**fields))


def opt_out(client, user_id="user-a"):
    async def save():
        await User.get_motor_collection().update_one({"_id": user_id}, {"$set": {"emailOptOut": True}})
    client.portal.call(save)


# --- MIME and base64url ---------------------------------------------------------------------------

def test_message_is_multipart_text_then_html(fake_gmail):
    message = gmail.build_message("leyla@example.com", "Aysel nudged you about 'Kitab oxu ✓'",
                                  "<p>Hi ✓</p>", "Hi ✓")
    parsed = email.message_from_bytes(message.as_bytes(), policy=email.policy.default)
    assert parsed["From"] == f"ListMates <{SENDER}>"
    assert (parsed["From"].addresses[0].display_name, parsed["From"].addresses[0].addr_spec) == ("ListMates", SENDER)
    assert parsed["To"] == "leyla@example.com"
    assert parsed["Subject"] == "Aysel nudged you about 'Kitab oxu ✓'"  # non-ASCII survives the header encoding
    assert parsed.get_content_type() == "multipart/alternative"
    assert [p.get_content_type() for p in parsed.iter_parts()] == ["text/plain", "text/html"]
    assert parts(parsed)["plain"].strip() == "Hi ✓"
    assert parts(parsed)["html"].strip() == "<p>Hi ✓</p>"


def test_subject_line_breaks_are_removed(fake_gmail):
    message = gmail.build_message("a@example.com", "Line one\r\nBcc: evil@example.com", "<p>x</p>", "x")
    assert message["Subject"] == "Line one Bcc: evil@example.com"
    assert message["Bcc"] is None


def test_raw_is_base64url(fake_gmail):
    message = gmail.build_message("a@example.com", "Subject ✓", "<p>" + "?>~" * 200 + "</p>", "ÿ" * 300)
    raw = gmail.encode_message(message)
    assert re.fullmatch(r"[A-Za-z0-9_-]+=*", raw)  # no + or /
    assert base64.urlsafe_b64decode(raw) == message.as_bytes()


def test_send_posts_the_raw_message_with_the_senders_token(fake_gmail):
    assert send(subject="Your report", text="Numbers") is True

    assert fake_gmail.token_forms == [{"client_id": "test-client-id", "client_secret": "test-client-secret",
                                       "refresh_token": "sender-refresh", "grant_type": "refresh_token"}]
    [request] = fake_gmail.send_requests
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer sender-access"
    [sent] = fake_gmail.sent
    assert (sent["To"], sent["Subject"]) == ("leyla@example.com", "Your report")


def test_sender_token_is_cached(fake_gmail):
    async def twice():
        await gmail.send_email("a@example.com", "One", "<p>1</p>", "1")
        await gmail.send_email("b@example.com", "Two", "<p>2</p>", "2")
    asyncio.run(twice())
    assert len(fake_gmail.token_forms) == 1
    assert len(fake_gmail.send_requests) == 2


# --- Not configured, errors -----------------------------------------------------------------------

@pytest.mark.parametrize("setting", ["GMAIL_SENDER_REFRESH_TOKEN", "GMAIL_SENDER_EMAIL", "GOOGLE_CLIENT_SECRET"])
def test_not_configured_skips_without_calls_and_logs_once(fake_gmail, monkeypatch, caplog, setting):
    monkeypatch.setattr(settings, setting, "")
    with caplog.at_level(logging.INFO, logger="listmates"):
        assert send() is False
        assert send() is False
    assert fake_gmail.token_forms == [] and fake_gmail.send_requests == []
    assert caplog.text.count("Gmail is not set up") == 1
    assert metrics.count("gmail_failed", minutes=5) == 0


def test_send_error_is_logged_and_counted(fake_gmail, caplog):
    fake_gmail.send_status = 500
    with caplog.at_level(logging.WARNING, logger="listmates"):
        assert send(to="secret.person@example.com") is False
    assert metrics.count("gmail_failed", minutes=5) == 1
    assert "Gmail send failed (GoogleApiError, 500)" in caplog.text
    for private in ("secret.person@example.com", "sender-refresh", "sender-access"):
        assert private not in caplog.text


def test_refused_sender_token_is_counted_and_explained(fake_gmail, caplog):
    fake_gmail.token_status, fake_gmail.token_body = 400, {"error": "invalid_grant"}
    with caplog.at_level(logging.ERROR, logger="listmates"):
        assert send() is False
    assert metrics.count("gmail_failed", minutes=5) == 1
    assert metrics.count("google_refresh_failed", minutes=5) == 0
    assert "scripts/gmail_authorize.py" in caplog.text


def test_unreachable_google_is_counted(fake_gmail, monkeypatch):
    def offline(request):
        raise httpx2.ConnectError("offline", request=request)
    monkeypatch.setattr(google_api, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(offline)))
    assert send() is False
    assert metrics.count("gmail_failed", minutes=5) == 1


# --- Templates ------------------------------------------------------------------------------------

def test_nudge_template_escapes_user_text():
    mail = email_templates.nudge_email("Leyla <script>", "<b>Tea & cake</b>", "https://x.test/lists/list_1",
                                       "https://x.test/settings")
    assert mail.subject == "Leyla <script> nudged you about '<b>Tea & cake</b>'"
    assert "&lt;b&gt;Tea &amp; cake&lt;/b&gt;" in mail.html and "<b>Tea" not in mail.html
    assert "<script>" not in mail.html
    assert "#1F7A8C" in mail.html  # the ListMates teal
    assert "<b>Tea & cake</b>" in mail.text and "https://x.test/lists/list_1" in mail.text


def test_nudge_template_with_emoji():
    mail = email_templates.nudge_email("Leyla", "Gym", "https://x.test/lists/list_1", "https://x.test/settings", "🐌")
    assert mail.subject == "Leyla nudged you 🐌 about 'Gym'"
    assert "🐌 Leyla nudged you</p>" in mail.html and "👋" not in mail.html


def test_report_template_without_ai():
    mail = email_templates.report_email({**REPORT, "ai": None}, "https://x.test/report", "https://x.test/settings")
    assert mail.subject == "Your ListMates report for November 2026"
    assert "Your November in numbers" in mail.html
    assert "Tips for next month" not in mail.html
    assert "- Tasks completed: 12 (3 missed)" in mail.text


# --- Nudge email ----------------------------------------------------------------------------------

@pytest.fixture
def can_nudge(client, monkeypatch):
    """user-b follows user-a, whose daily task item_4 "Go to the gym" (list_102) was missed today."""
    monkeypatch.setattr(dates, "today_in_baku", lambda: date(2026, 12, 1))

    async def setup():
        await Follow(followerId="user-b", followingId="user-a", status="accepted").insert()
        await TodoList.get_motor_collection().update_one(
            {"_id": "list_102", "items.id": "item_4"}, {"$set": {"items.$.missedOn": ["2026-12-01"]}})
    client.portal.call(setup)
    return client


def nudge(client):
    return client.post("/api/v1/lists/list_102/items/item_4/nudge", headers=auth("b"))


def test_nudge_sends_an_email(can_nudge, fake_gmail):
    assert nudge(can_nudge).status_code == 201
    [sent] = fake_gmail.sent
    assert sent["To"] == "user-a@listmates.test"
    assert sent["Subject"] == "Leyla Hasanova nudged you about 'Go to the gym'"
    body = parts(sent)
    assert 'href="https://listmates.test/lists/list_102"' in body["html"]
    assert 'href="https://listmates.test/settings"' in body["html"]
    assert "Open the list: https://listmates.test/lists/list_102" in body["plain"]


def test_nudge_email_has_the_emoji(can_nudge, fake_gmail):
    response = can_nudge.post("/api/v1/lists/list_102/items/item_4/nudge", headers=auth("b"), json={"emoji": "🪦"})
    assert response.status_code == 201
    [sent] = fake_gmail.sent
    assert sent["Subject"] == "Leyla Hasanova nudged you 🪦 about 'Go to the gym'"


def test_nudge_respects_email_opt_out(can_nudge, fake_gmail):
    opt_out(can_nudge, "user-a")
    assert nudge(can_nudge).status_code == 201
    assert fake_gmail.send_requests == [] and fake_gmail.token_forms == []


def test_gmail_error_does_not_break_the_nudge(can_nudge, fake_gmail):
    fake_gmail.send_status = 500
    assert nudge(can_nudge).status_code == 201
    assert len(can_nudge.portal.call(lambda: Notification.find({"type": "nudge"}).to_list())) == 1
    assert metrics.count("gmail_failed", minutes=5) == 1


def test_nudge_without_gmail_set_up_calls_nothing(can_nudge, fake_gmail, monkeypatch):
    monkeypatch.setattr(settings, "GMAIL_SENDER_REFRESH_TOKEN", "")
    assert nudge(can_nudge).status_code == 201
    assert fake_gmail.send_requests == [] and fake_gmail.token_forms == []


# --- POST /reports/{month}/email ------------------------------------------------------------------

def save_report(client, user_id="user-a", report=REPORT):
    client.portal.call(store.save_report, user_id, report["month"], report["stats"], report["ai"], "")


def email_report(client, month="2026-11", who="a"):
    return client.post(f"/api/v1/reports/{month}/email", headers=auth(who))


def test_report_email_endpoint(client, fake_gmail):
    save_report(client)
    response = email_report(client)
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {"month": "2026-11", "sentTo": "user-a@listmates.test"}
    assert response.json()["message"] == "Report for 2026-11 sent to user-a@listmates.test."

    [sent] = fake_gmail.sent
    assert (sent["To"], sent["Subject"]) == ("user-a@listmates.test", "Your ListMates report for November 2026")
    html, text = parts(sent)["html"], parts(sent)["plain"]
    assert "A steady November" in html and "Plan the night before." in html
    assert "Streak of 5 &lt;wow&gt;." in html  # AI text is escaped too
    assert 'href="https://listmates.test/report"' in html
    assert "- Completion rate: 80% (completed out of completed + missed)" in text
    assert "See the full report: https://listmates.test/report" in text


def test_report_email_only_your_own_report(client, fake_gmail):
    save_report(client, "user-b")
    assert email_report(client, who="a").json()["error"]["code"] == "REPORT_NOT_FOUND"
    assert fake_gmail.send_requests == []


@pytest.mark.parametrize("month, status, code", [
    ("2026-10", 404, "REPORT_NOT_FOUND"),
    ("2026-13", 400, "VALIDATION_ERROR"),
    ("november", 400, "VALIDATION_ERROR"),
])
def test_report_email_errors(client, fake_gmail, month, status, code):
    save_report(client)
    response = email_report(client, month)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


def test_report_email_needs_sign_in(client):
    assert client.post("/api/v1/reports/2026-11/email").status_code == 401


def test_report_email_opted_out_is_409(client, fake_gmail):
    save_report(client)
    opt_out(client)
    response = email_report(client)
    assert (response.status_code, response.json()["error"]["code"]) == (409, "EMAIL_OPTED_OUT")
    assert fake_gmail.send_requests == []


def test_report_email_gmail_error_is_503(client, fake_gmail):
    save_report(client)
    fake_gmail.send_status = 500
    response = email_report(client)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "EMAIL_UNAVAILABLE")


def test_report_email_not_configured_is_503(client, fake_gmail, monkeypatch):
    save_report(client)
    monkeypatch.setattr(settings, "GMAIL_SENDER_EMAIL", "")
    response = email_report(client)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "EMAIL_UNAVAILABLE")
    assert fake_gmail.send_requests == []


# --- The monthly job ------------------------------------------------------------------------------

def test_monthly_job_emails_each_report_but_not_opted_out_users(client, fake_gmail, monkeypatch):
    async def good_answer(system, user, max_tokens=800):
        return REPORT["ai"]
    monkeypatch.setattr(ai, "ask_json", good_answer)

    async def november_events():
        for user_id in ("user-a", "user-b"):
            await ActivityEvent(userId=user_id, type="task_completed", itemId="item_1",
                                createdAt=datetime(2026, 11, 10, 12, tzinfo=TIMEZONE)).insert()
    client.portal.call(november_events)
    opt_out(client, "user-b")

    result = client.portal.call(generate_all_reports, datetime(2026, 12, 1, 9, tzinfo=TIMEZONE))
    assert result == {"generated": 2, "failed": 0}
    assert [m["To"] for m in fake_gmail.sent] == ["user-a@listmates.test"]
    assert fake_gmail.sent[0]["Subject"] == "Your ListMates report for November 2026"


def test_monthly_job_goes_on_when_gmail_fails(client, fake_gmail, monkeypatch):
    async def no_ai(system, user, max_tokens=800):
        raise ai.AiError("down")
    monkeypatch.setattr(ai, "ask_json", no_ai)
    fake_gmail.send_status = 500

    async def november_events():
        for user_id in ("user-a", "user-b"):
            await ActivityEvent(userId=user_id, type="task_completed", itemId="item_1",
                                createdAt=datetime(2026, 11, 10, 12, tzinfo=TIMEZONE)).insert()
    client.portal.call(november_events)
    result = client.portal.call(generate_all_reports, datetime(2026, 12, 1, 9, tzinfo=TIMEZONE))
    assert result == {"generated": 2, "failed": 0}
    assert len(fake_gmail.send_requests) == 2  # tried both, the failure didn't stop the job
    assert metrics.count("gmail_failed", minutes=5) == 2


# --- scripts/gmail_authorize.py -------------------------------------------------------------------

def load_script():
    path = Path(__file__).resolve().parent.parent / "scripts" / "gmail_authorize.py"
    spec = importlib.util.spec_from_file_location("gmail_authorize", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_authorize_url_asks_for_gmail_send_offline(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    script = load_script()
    url = urlparse(script.build_authorize_url("the-state"))
    query = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    assert query == {"client_id": "test-client-id", "redirect_uri": "http://localhost:8765/",
                     "response_type": "code", "scope": "https://www.googleapis.com/auth/gmail.send",
                     "access_type": "offline", "prompt": "consent", "state": "the-state"}


def test_authorize_callback_parsing():
    script = load_script()
    assert script.read_callback("/?code=abc&state=s1", "s1") == ("abc", None)
    assert script.read_callback("/?code=abc&state=other", "s1") == (None, "state_mismatch")
    assert script.read_callback("/?error=access_denied&state=s1", "s1") == (None, "access_denied")
    assert script.read_callback("/favicon.ico", "s1") == (None, None)
    assert script.refresh_token_from({"refresh_token": "r"}) == "r"
    with pytest.raises(SystemExit):
        script.refresh_token_from({"access_token": "a"})
