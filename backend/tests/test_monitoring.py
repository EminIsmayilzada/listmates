"""Monitoring (issue #24): the request metrics middleware, app/monitoring.py and app/telegram.py.

The rules run on a fake clock with a fake send(), so nothing waits and nothing is sent. Telegram
itself is faked with an httpx2 MockTransport (FakeTelegram): no internet, no real bot token.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import metrics, monitoring, telegram
from app.config import TIMEZONE, settings
from app.main import app
from app.models import ActivityEvent
from app.routes import health
from app.scheduler import scheduler

TOKEN = "123456789:SECRET-bot-token"
CHAT_ID = "-1001234567890"
BAKU_NOON = datetime(2026, 12, 5, 14, 3, 9, tzinfo=TIMEZONE)
DOCS = Path(__file__).resolve().parents[2] / "docs" / "monitoring.md"


@pytest.fixture(autouse=True)
def clean_metrics():
    metrics.reset()
    yield
    metrics.reset()


class FakeTelegram:
    """Telegram's sendMessage endpoint. `requests` holds every request it got."""

    def __init__(self):
        self.requests: list[httpx2.Request] = []
        self.status = 200
        self.answer: dict = {"ok": True, "result": {"message_id": 1}}
        self.offline = False

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.offline:
            raise httpx2.ConnectError(f"cannot reach {request.url}", request=request)
        return httpx2.Response(self.status, json=self.answer)

    @property
    def texts(self) -> list[str]:
        return [json.loads(request.content)["text"] for request in self.requests]


@pytest.fixture
def fake_telegram(monkeypatch) -> FakeTelegram:
    """Telegram set up (a made-up bot token and chat), talking to FakeTelegram."""
    fake = FakeTelegram()
    monkeypatch.setattr(telegram, "_make_client", lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", CHAT_ID)
    monkeypatch.setattr(telegram, "_warned_not_configured", False)
    return fake


@pytest.fixture
def unset_telegram(monkeypatch) -> FakeTelegram:
    """Telegram NOT set up; FakeTelegram would record any request that still went out."""
    fake = FakeTelegram()
    monkeypatch.setattr(telegram, "_make_client", lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    monkeypatch.setattr(telegram, "_warned_not_configured", False)
    return fake


class Harness:
    """A Monitor on a fake clock, with a fake send(), a fake MongoDB ping and no completed tasks in
    the (fake) activity_events. No rules given: all of them. The tasks_completed tests below use the
    real count on mongomock instead."""

    def __init__(self, *rules: str):
        self.clock = monitoring._FakeClock()
        self.sent: list[str] = []
        self.db_up = True
        self.monitor = monitoring.Monitor(list(rules) or None, send=self._send, ping=self._ping, clock=self.clock,
                                          wall_clock=lambda: BAKU_NOON, count_activity=self._count_activity)

    async def _count_activity(self, type, start, end) -> int:
        return 0

    async def _send(self, text: str) -> bool:
        self.sent.append(text)
        return True

    async def _ping(self) -> None:
        if not self.db_up:
            raise ConnectionError("no route to host")

    @property
    def now(self) -> float:
        return self.clock()

    def check(self) -> list[str]:
        return asyncio.run(self.monitor.check())

    def minutes_pass(self, minutes: float) -> None:
        self.clock.advance(minutes * 60)


def requests(now: float, how_many: int, seconds: float = 0.1, status: int = 200) -> None:
    for _ in range(how_many):
        metrics.record_request(status, seconds, now)


def record(name: str, now: float, times: int = 1) -> None:
    for _ in range(times):
        metrics.record(name, now)


def titles(messages: list[str]) -> list[str]:
    return [message.split("\n", 1)[0] for message in messages]


# --- The request metrics middleware -----------------------------------------------------------------

def test_every_request_is_recorded(client):
    client.get("/health")
    client.get("/api/v1/lists/list_101")  # 401 without a token
    client.get("/no/such/route")  # 404
    how_many, total = metrics.summary(metrics.REQUEST_SECONDS, minutes=5)
    assert how_many == 3
    assert total >= 0
    assert metrics.count(metrics.SERVER_ERRORS, minutes=5) == 0  # 4xx is the client's fault, not ours


def test_a_503_counts_as_a_server_error(client, monkeypatch):
    async def broken_ping():
        raise ConnectionError("no route to host")

    monkeypatch.setattr(health.db, "ping_db", broken_ping)
    assert client.get("/health").status_code == 503
    assert metrics.count(metrics.SERVER_ERRORS, minutes=5) == 1
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=5)[0] == 1


def test_an_unexpected_error_counts_as_a_server_error(client, monkeypatch):
    def broken_success(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(health, "success", broken_success)
    quiet_client = TestClient(app, raise_server_exceptions=False)  # the app is already started by `client`
    assert quiet_client.get("/health").status_code == 500
    assert metrics.count(metrics.SERVER_ERRORS, minutes=5) == 1
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=5)[0] == 1


def test_duration_stops_at_the_last_byte_not_after_background_work():
    clock = monitoring._FakeClock(start=500.0)

    async def inner(scope, receive, send):
        clock.advance(0.25)  # the handler
        await send({"type": "http.response.start", "status": 201, "headers": []})
        await send({"type": "http.response.body", "body": b"part", "more_body": True})
        clock.advance(0.5)  # streaming the rest
        await send({"type": "http.response.body", "body": b"end"})
        clock.advance(30)  # background tasks (calendar sync, emails) run after the response

    async def ignore(message):
        pass

    middleware = metrics.RequestMetricsMiddleware(inner, clock=clock)
    asyncio.run(middleware({"type": "http"}, None, ignore))
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=5, now=clock()) == (1, 0.75)


def test_a_request_that_raises_is_recorded_once_as_500():
    clock = monitoring._FakeClock(start=500.0)

    async def inner(scope, receive, send):
        clock.advance(1)
        raise RuntimeError("bug")

    middleware = metrics.RequestMetricsMiddleware(inner, clock=clock)
    with pytest.raises(RuntimeError):
        asyncio.run(middleware({"type": "http"}, None, None))
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=5, now=clock()) == (1, 1.0)
    assert metrics.count(metrics.SERVER_ERRORS, minutes=5, now=clock()) == 1


def test_lifespan_and_websocket_scopes_are_not_requests():
    async def inner(scope, receive, send):
        pass

    asyncio.run(metrics.RequestMetricsMiddleware(inner)({"type": "lifespan"}, None, None))
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=5) == (0, 0.0)


def test_summary_is_a_rolling_window():
    for moment, seconds in [(1000.0, 1.0), (1200.0, 2.0), (1500.0, 4.0)]:
        metrics.observe("x", seconds, now=moment)
    assert metrics.summary("x", minutes=11, now=1600.0) == (3, 7.0)  # window starts at 940
    assert metrics.summary("x", minutes=10, now=1600.0) == (2, 6.0)  # starts at 1000: exactly 10 minutes old is out
    assert metrics.summary("x", minutes=5, now=1600.0) == (1, 4.0)  # starts at 1300
    assert metrics.summary("other", minutes=5, now=1600.0) == (0, 0.0)


def test_observed_numbers_are_kept_for_one_hour_only():
    metrics.observe("x", 1.0, now=0.0)
    metrics.observe("x", 2.0, now=metrics.KEEP_OBSERVED_SECONDS + 10)
    assert metrics.summary("x", minutes=24 * 60, now=metrics.KEEP_OBSERVED_SECONDS + 20) == (1, 2.0)


# --- Rule 1: MongoDB --------------------------------------------------------------------------------

def test_mongodb_alerts_after_two_failed_pings_in_a_row_then_recovers():
    harness = Harness("mongodb")
    harness.db_up = False
    assert harness.check() == []  # one failed ping is not enough
    harness.minutes_pass(1)
    assert harness.check() == [
        "[ALERT] MongoDB is unreachable\n"
        "Rule: mongodb\n"
        "Failed pings in a row: 2 (alert at 2). Last error: ConnectionError.\n"
        "Time: 2026-12-05 14:03:09 (Baku)\n"
        "Environment: test"]
    harness.db_up = True
    harness.minutes_pass(1)
    assert harness.check() == [
        "[RECOVERED] MongoDB is reachable again\n"
        "Rule: mongodb\n"
        "The database answered the ping.\n"
        "Time: 2026-12-05 14:03:09 (Baku)\n"
        "Environment: test"]
    assert len(harness.sent) == 2


def test_mongodb_failures_must_be_in_a_row():
    harness = Harness("mongodb")
    for up in [False, True, False, True, False]:
        harness.db_up = up
        assert harness.check() == []
        harness.minutes_pass(1)


# --- Rule 2: server errors --------------------------------------------------------------------------

def test_server_errors_alert_above_ten_in_five_minutes():
    harness = Harness("server_errors")
    requests(harness.now, 10, status=500)
    requests(harness.now, 50)  # successful requests do not dilute it: it is a count, not a rate
    assert harness.check() == []
    harness.minutes_pass(1)
    requests(harness.now, 1, status=503)
    message, = harness.check()
    assert message.startswith("[ALERT] Too many server errors\nRule: server_errors\n"
                              "Responses with status 5xx in the last 5 minutes: 11 (alert above 10).\n")


def test_server_errors_older_than_five_minutes_do_not_count():
    harness = Harness("server_errors")
    requests(harness.now, 6, status=500)
    harness.minutes_pass(5)
    requests(harness.now, 6, status=500)
    assert harness.check() == []  # the first 6 are exactly 5 minutes old: out of the window


def test_server_errors_recover_when_the_window_passes():
    harness = Harness("server_errors")
    requests(harness.now, 11, status=500)
    assert titles(harness.check()) == ["[ALERT] Too many server errors"]
    harness.minutes_pass(5)
    message, = harness.check()
    assert message.startswith("[RECOVERED] Server errors are back to normal\nRule: server_errors\n"
                              "Responses with status 5xx in the last 5 minutes: 0 (alert above 10).\n")


# --- Rule 3: slow responses -------------------------------------------------------------------------

def test_slow_responses_alert_over_three_seconds_with_twenty_requests():
    harness = Harness("slow_responses")
    requests(harness.now, 19, seconds=5.0)
    assert harness.check() == []  # too few requests to judge
    requests(harness.now, 1, seconds=1.0)  # 20 requests, average (19*5 + 1) / 20 = 4.8 s
    message, = harness.check()
    assert message.startswith(
        "[ALERT] Responses are slow\nRule: slow_responses\n"
        "Average response time in the last 5 minutes: 4.80 s over 20 requests "
        "(alert above 3 s with at least 20 requests).\n")


def test_an_average_of_exactly_three_seconds_is_fine():
    harness = Harness("slow_responses")
    requests(harness.now, 40, seconds=3.0)
    assert harness.check() == []


def test_slow_responses_recover_when_fast_again():
    harness = Harness("slow_responses")
    requests(harness.now, 25, seconds=4.0)
    assert titles(harness.check()) == ["[ALERT] Responses are slow"]
    harness.minutes_pass(5)
    requests(harness.now, 30, seconds=0.2)
    message, = harness.check()
    assert message.startswith("[RECOVERED] Response times are back to normal\nRule: slow_responses\n"
                              "Average response time in the last 5 minutes: 0.20 s over 30 requests")


# --- Rule 4: AI failures ----------------------------------------------------------------------------

def test_ai_alerts_above_ten_percent_with_ten_calls():
    harness = Harness("ai_failures")
    record("ai_success", harness.now, 9)
    record("ai_failure", harness.now, 1)
    assert harness.check() == []  # exactly 10%: not above
    record("ai_failure", harness.now, 1)  # 2 of 11
    message, = harness.check()
    assert message.startswith("[ALERT] AI calls are failing\nRule: ai_failures\n"
                              "Failed AI calls in the last hour: 2 of 11 (18.2%; alert above 10% "
                              "with at least 10 calls).\n")


def test_ai_needs_at_least_ten_calls():
    harness = Harness("ai_failures")
    record("ai_failure", harness.now, 9)
    assert harness.check() == []


def test_an_unusable_answer_is_one_failed_call():
    """It records ai_success, ai_failure and ai_unusable: one call, failed. 7 good + 2 unusable = 9 calls,
    too few (counted naively it would be 11 calls with 2 failures, and alert)."""
    harness = Harness("ai_failures")
    record("ai_success", harness.now, 7)
    for _ in range(2):
        for name in ("ai_success", "ai_failure", "ai_unusable"):
            metrics.record(name, harness.now)
    assert harness.check() == []
    record("ai_success", harness.now, 1)  # 10 calls, 2 failed
    message, = harness.check()
    assert "Failed AI calls in the last hour: 2 of 10 (20.0%;" in message


def test_ai_window_is_one_hour():
    harness = Harness("ai_failures")
    record("ai_failure", harness.now, 10)
    assert titles(harness.check()) == ["[ALERT] AI calls are failing"]
    harness.minutes_pass(59)
    assert titles(harness.check()) == ["[ALERT] AI calls are failing"]  # 59 minutes old: still counted
    harness.minutes_pass(1)  # 60 minutes old: out of the window
    message, = harness.check()
    assert message.startswith("[RECOVERED] AI calls are working again\nRule: ai_failures\n"
                              "Failed AI calls in the last hour: 0 of 0 (0.0%;")


# --- Rule 5: Google token refresh -------------------------------------------------------------------

def test_google_alerts_at_three_refresh_failures_in_ten_minutes():
    harness = Harness("google_refresh")
    record("google_refresh_failed", harness.now, 2)
    assert harness.check() == []
    harness.minutes_pass(9)
    record("google_refresh_failed", harness.now)
    message, = harness.check()
    assert message.startswith("[ALERT] Google token refresh is failing\nRule: google_refresh\n"
                              "Failed Google token refreshes in the last 10 minutes: 3 (alert at 3).\n")
    harness.minutes_pass(1)  # the first two are now 10 minutes old
    assert titles(harness.check()) == ["[RECOVERED] Google token refresh is working again"]


def test_reconnect_needed_is_not_a_refresh_failure():
    """invalid_grant is the user's state (app/google_api.py records nothing), so it never alerts."""
    harness = Harness("google_refresh")
    record("google_refresh_failed", harness.now, 2)
    assert harness.check() == []


# --- Cooldown and recovery --------------------------------------------------------------------------

# --- tasks_completed: read from activity_events (mongomock) -------------------------------------

class TasksHarness:
    """The tasks_completed rule with the real store.count_activity on mongomock, on a fake clock.
    The wall clock (the rule's 24-hour window) moves with the fake clock."""

    def __init__(self, client):
        self.client = client
        self.clock = monitoring._FakeClock()
        self.started = self.clock()
        self.sent: list[str] = []
        self.monitor = monitoring.Monitor(["tasks_completed"], send=self._send, clock=self.clock,
                                          wall_clock=self.wall)

    async def _send(self, text: str) -> bool:
        self.sent.append(text)
        return True

    def wall(self) -> datetime:
        return BAKU_NOON + timedelta(seconds=self.clock() - self.started)

    def check(self) -> list[str]:
        return self.client.portal.call(self.monitor.check)

    def hours_pass(self, hours: float) -> None:
        self.clock.advance(hours * 3600)

    def events(self, *hours_ago: float, type: str = "task_completed") -> None:
        """activity_events of this type, this many hours before the current wall clock."""
        now = self.wall()

        async def insert():
            for hours in hours_ago:
                await ActivityEvent(userId="user-a", type=type, createdAt=now - timedelta(hours=hours)).insert()
        self.client.portal.call(insert)


def test_tasks_completed_alerts_after_a_day_without_completions(client):
    harness = TasksHarness(client)
    harness.events(*[24 + 11 * number for number in range(1, 15)])  # 14 in the 7 days before, none since
    message, = harness.check()
    assert message.startswith("[ALERT] No tasks were completed in the last 24 hours\nRule: tasks_completed\n"
                              "Tasks completed in the last 24 hours: 0 (alert at 0; 14 completions in the 7 days "
                              "before).\n")


def test_tasks_completed_never_alerts_on_an_empty_database(client):
    harness = TasksHarness(client)
    assert harness.check() == []
    harness.hours_pass(24 * 10)
    assert harness.check() == []


def test_tasks_completed_is_fine_with_one_completion_today(client):
    harness = TasksHarness(client)
    harness.events(23.9, 30, 50)
    assert harness.check() == []


def test_tasks_completed_counts_only_completions_in_the_windows(client):
    harness = TasksHarness(client)
    harness.events(24 * 8 + 1)  # older than the 7 days before: a long-dead database does not alert
    harness.events(2, 3, type="task_created")  # other activity is not a completion
    harness.events(2, type="game_played")
    assert harness.check() == []
    harness.events(30)  # one completion in the 7 days before
    assert titles(harness.check()) == ["[ALERT] No tasks were completed in the last 24 hours"]


def test_tasks_completed_recovers_at_the_next_completion(client):
    harness = TasksHarness(client)
    harness.events(30, 40)
    assert titles(harness.check()) == ["[ALERT] No tasks were completed in the last 24 hours"]
    harness.hours_pass(1 / 60)
    harness.events(0.5 / 60)  # someone completed a task half a minute ago
    message, = harness.check()
    assert message.startswith("[RECOVERED] Tasks are being completed again\nRule: tasks_completed\n"
                              "Tasks completed in the last 24 hours: 1 (alert at 0; 2 completions in the 7 days "
                              "before).\n")
    assert harness.check() == []


def test_tasks_completed_reminds_every_six_hours_not_fifteen_minutes(client):
    harness = TasksHarness(client)
    harness.events(30, 40, 50)
    assert len(harness.check()) == 1
    harness.hours_pass(0.25)  # 15 minutes: the other rules would remind here
    assert harness.check() == []
    harness.hours_pass(5.75 - 1 / 60)  # 5 h 59 min after the alert
    assert harness.check() == []
    harness.hours_pass(1 / 60)  # 6 hours after the alert
    assert titles(harness.check()) == ["[ALERT] No tasks were completed in the last 24 hours"]
    assert len(harness.sent) == 2


def test_only_tasks_completed_has_the_six_hour_cooldown():
    cooldowns = {name: rule.cooldown_seconds for name, rule in monitoring.RULES.items()}
    assert cooldowns.pop("tasks_completed") == 6 * 60 * 60
    assert set(cooldowns.values()) == {15 * 60}
    assert len(cooldowns) == 5


def test_count_activity_counts_one_type_for_every_user(client):
    async def insert():
        for user, type, hours in [("user-a", "task_completed", 1), ("user-b", "task_completed", 2),
                                  ("user-a", "task_created", 1), ("user-b", "task_completed", 30)]:
            await ActivityEvent(userId=user, type=type, createdAt=BAKU_NOON - timedelta(hours=hours)).insert()
    client.portal.call(insert)
    count = client.portal.call(monitoring.store.count_activity, "task_completed",
                               BAKU_NOON - timedelta(hours=24), BAKU_NOON)
    assert count == 2


def test_a_rule_alerts_at_most_once_per_fifteen_minutes():
    harness = Harness("server_errors")
    alerts = []
    for minute in range(31):  # still bad all the time: 11 errors every minute
        requests(harness.now, 11, status=500)
        alerts += [(minute, title) for title in titles(harness.check())]
        harness.minutes_pass(1)
    assert alerts == [(0, "[ALERT] Too many server errors"), (15, "[ALERT] Too many server errors"),
                      (30, "[ALERT] Too many server errors")]


def test_recovered_is_sent_once_and_only_after_an_alert():
    harness = Harness("google_refresh")
    assert harness.check() == []  # fine, and never alerted: no [RECOVERED]
    record("google_refresh_failed", harness.now, 3)
    harness.check()
    harness.minutes_pass(11)
    assert titles(harness.check()) == ["[RECOVERED] Google token refresh is working again"]
    harness.minutes_pass(1)
    assert harness.check() == []
    assert titles(harness.sent) == ["[ALERT] Google token refresh is failing",
                                    "[RECOVERED] Google token refresh is working again"]


def test_flapping_does_not_alert_again_within_fifteen_minutes():
    harness = Harness("mongodb")
    harness.db_up = False
    harness.check()
    harness.minutes_pass(1)
    assert titles(harness.check()) == ["[ALERT] MongoDB is unreachable"]  # minute 1
    harness.db_up = True
    harness.minutes_pass(1)
    assert titles(harness.check()) == ["[RECOVERED] MongoDB is reachable again"]  # minute 2
    harness.db_up = False
    sent = []
    for _ in range(14):  # minutes 3 to 16: down again
        harness.minutes_pass(1)
        sent += titles(harness.check())
    assert sent == ["[ALERT] MongoDB is unreachable"]
    assert titles(harness.sent).count("[ALERT] MongoDB is unreachable") == 2


def test_flapping_alert_comes_exactly_fifteen_minutes_after_the_last():
    harness = Harness("google_refresh")
    record("google_refresh_failed", harness.now, 3)
    assert titles(harness.check()) == ["[ALERT] Google token refresh is failing"]  # minute 0
    harness.minutes_pass(10)
    assert titles(harness.check()) == ["[RECOVERED] Google token refresh is working again"]  # minute 10
    record("google_refresh_failed", harness.now, 3)
    assert harness.check() == []  # minute 10: bad again, but alerted 10 minutes ago
    harness.minutes_pass(4)
    record("google_refresh_failed", harness.now, 3)
    assert harness.check() == []  # minute 14
    harness.minutes_pass(1)
    assert titles(harness.check()) == ["[ALERT] Google token refresh is failing"]  # minute 15


def test_rules_are_independent():
    harness = Harness()  # every rule
    harness.db_up = False
    requests(harness.now, 11, status=500)
    record("google_refresh_failed", harness.now, 3)
    assert titles(harness.check()) == ["[ALERT] Too many server errors", "[ALERT] Google token refresh is failing"]
    harness.minutes_pass(1)
    assert titles(harness.check()) == ["[ALERT] MongoDB is unreachable"]


def test_a_broken_rule_does_not_stop_the_others(monkeypatch, caplog):
    def broken_summary(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(metrics, "summary", broken_summary)
    harness = Harness("slow_responses", "google_refresh")
    record("google_refresh_failed", harness.now, 3)
    with caplog.at_level(logging.WARNING, logger="listmates"):
        assert titles(harness.check()) == ["[ALERT] Google token refresh is failing"]
    assert "Monitoring rule slow_responses could not run (RuntimeError)" in caplog.text


def test_a_failing_send_does_not_break_the_check(caplog):
    harness = Harness("google_refresh")

    async def broken_send(text):
        raise RuntimeError("down")

    harness.monitor.send = broken_send
    record("google_refresh_failed", harness.now, 3)
    with caplog.at_level(logging.WARNING, logger="listmates"):
        assert titles(harness.check()) == ["[ALERT] Google token refresh is failing"]
    assert "Monitoring: [ALERT] Google token refresh is failing" in caplog.text
    assert "Monitoring message not sent (RuntimeError)" in caplog.text


def test_message_time_is_baku_time():
    harness = Harness("google_refresh")
    harness.monitor.wall_clock = lambda: datetime(2026, 12, 5, 10, 3, 9, tzinfo=timezone.utc)
    record("google_refresh_failed", harness.now, 3)
    message, = harness.check()
    assert "\nTime: 2026-12-05 14:03:09 (Baku)\n" in message


def test_message_names_app_env(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    harness = Harness("google_refresh")
    record("google_refresh_failed", harness.now, 3)
    message, = harness.check()
    assert message.endswith("\nEnvironment: production")


def test_the_scheduled_monitor_sends_through_telegram(fake_telegram, monkeypatch):
    """The default Monitor (as in run_checks) uses telegram.send_message and db.ping_db."""
    async def broken_ping():
        raise ConnectionError("no route to host")

    monkeypatch.setattr(monitoring.db, "ping_db", broken_ping)
    fresh = monitoring.Monitor(["mongodb"])
    monkeypatch.setattr(monitoring, "monitor", fresh)
    asyncio.run(monitoring.run_checks())  # one failed ping: nothing yet
    asyncio.run(monitoring.run_checks())  # the second in a row alerts
    assert titles(fake_telegram.texts) == ["[ALERT] MongoDB is unreachable"]


def test_monitoring_runs_every_minute_but_not_in_tests():
    job = scheduler.get_job("monitoring")
    assert job.func is monitoring.run_checks
    assert job.trigger.interval.total_seconds() == 60
    assert job.max_instances == 1
    assert scheduler.running is False


# --- app/telegram.py --------------------------------------------------------------------------------

def test_send_message_posts_to_the_bot_api(fake_telegram):
    assert asyncio.run(telegram.send_message("[TEST] hello ✓")) is True
    request, = fake_telegram.requests
    assert request.method == "POST"
    assert str(request.url) == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert json.loads(request.content) == {"chat_id": CHAT_ID, "text": "[TEST] hello ✓",
                                           "disable_web_page_preview": True}


def test_not_configured_sends_nothing(unset_telegram, caplog):
    with caplog.at_level(logging.INFO, logger="listmates"):
        assert asyncio.run(telegram.send_message("hello")) is False
        assert asyncio.run(telegram.send_message("hello")) is False
    assert unset_telegram.requests == []
    assert caplog.text.count("Telegram is not set up") == 1  # logged once


@pytest.mark.parametrize("token, chat_id", [("", CHAT_ID), (TOKEN, ""), ("  ", CHAT_ID)])
def test_half_configured_sends_nothing(unset_telegram, monkeypatch, token, chat_id):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", chat_id)
    assert asyncio.run(telegram.send_message("hello")) is False
    assert unset_telegram.requests == []


def test_monitor_without_telegram_makes_no_call(unset_telegram):
    monitor = monitoring.Monitor(["google_refresh"])
    record("google_refresh_failed", monitor.clock(), 3)
    assert titles(asyncio.run(monitor.check())) == ["[ALERT] Google token refresh is failing"]  # still logged
    assert unset_telegram.requests == []


def test_telegram_refusal_is_logged_without_the_token(fake_telegram, caplog):
    fake_telegram.status = 400
    fake_telegram.answer = {"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}
    with caplog.at_level(logging.DEBUG):
        assert asyncio.run(telegram.send_message("hello")) is False
    assert "Telegram message not sent (400, Bad Request: chat not found)" in caplog.text
    assert "SECRET" not in caplog.text


def test_telegram_offline_is_logged_without_the_token(fake_telegram, caplog):
    fake_telegram.offline = True  # the error's own text contains the URL, and so the token
    with caplog.at_level(logging.DEBUG):
        assert asyncio.run(telegram.send_message("hello")) is False
    assert "Telegram message not sent (ConnectError)" in caplog.text
    assert "SECRET" not in caplog.text


def test_httpx2_request_log_never_shows_the_token(fake_telegram, caplog):
    """httpx2 logs "HTTP Request: POST <url>" at INFO; for Telegram that line is dropped."""
    with caplog.at_level(logging.DEBUG):
        assert asyncio.run(telegram.send_message("hello")) is True
    assert "SECRET" not in caplog.text
    assert "api.telegram.org" not in caplog.text


def test_long_messages_are_cut_to_telegrams_limit(fake_telegram):
    asyncio.run(telegram.send_message("x" * 5000))
    assert fake_telegram.texts == ["x" * telegram.MAX_LENGTH]


# --- python -m app.monitoring -----------------------------------------------------------------------

def test_cli_test_sends_one_test_message(fake_telegram, capsys):
    assert monitoring.main(["test"]) == 0
    message, = fake_telegram.texts
    lines = message.split("\n")
    assert lines[0] == "[TEST] ListMates monitoring works"
    assert lines[1].startswith("Time: ") and lines[1].endswith(" (Baku)")
    assert lines[2] == "Environment: test"
    assert "Sent:" in capsys.readouterr().out


def test_cli_needs_telegram_settings(unset_telegram, capsys):
    assert monitoring.main(["test"]) == 1
    assert monitoring.main(["simulate", "mongodb"]) == 1
    assert unset_telegram.requests == []
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().err


def test_cli_fails_when_telegram_refuses(fake_telegram, capsys):
    fake_telegram.status = 401
    fake_telegram.answer = {"ok": False, "error_code": 401, "description": "Unauthorized"}
    assert monitoring.main(["test"]) == 1
    assert "NOT sent" in capsys.readouterr().out


@pytest.mark.parametrize("rule", list(monitoring.RULES))
def test_cli_simulate_sends_the_real_alert_then_recovered(fake_telegram, rule):
    assert monitoring.main(["simulate", rule]) == 0
    alert, recovered = fake_telegram.texts
    rule_info = monitoring.RULES[rule]
    assert alert.startswith(f"[ALERT] {rule_info.alert}\nRule: {rule}\n")
    assert recovered.startswith(f"[RECOVERED] {rule_info.recovered}\nRule: {rule}\n")
    for message in (alert, recovered):
        assert message.endswith("\nEnvironment: test")
    assert metrics.summary(metrics.REQUEST_SECONDS, minutes=60) == (0, 0.0)  # no made-up numbers left behind


def test_simulated_numbers_go_through_the_rule_code():
    sent = []

    async def keep(text):
        sent.append(text)
        return True

    messages = asyncio.run(monitoring.simulate("ai_failures", send=keep))
    assert messages == sent
    assert "Failed AI calls in the last hour: 4 of 13 (30.8%;" in sent[0]
    assert "Failed AI calls in the last hour: 0 of 12 (0.0%;" in sent[1]
    mongodb = asyncio.run(monitoring.simulate("mongodb", send=keep))
    assert "Failed pings in a row: 2 (alert at 2). Last error: SimulatedOutage." in mongodb[0]
    tasks = asyncio.run(monitoring.simulate("tasks_completed", send=keep))
    assert "Tasks completed in the last 24 hours: 0 (alert at 0; 14 completions in the 7 days before)." in tasks[0]
    assert "Tasks completed in the last 24 hours: 1 (alert at 0; 14 completions in the 7 days before)." in tasks[1]


def test_cli_help_lists_every_rule(capsys):
    with pytest.raises(SystemExit) as stop:
        monitoring.main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert "test" in out and "simulate" in out
    for rule in monitoring.RULES:
        assert rule in out


def test_cli_rejects_an_unknown_rule(fake_telegram, capsys):
    with pytest.raises(SystemExit) as stop:
        monitoring.main(["simulate", "disk_full"])
    assert stop.value.code == 2
    assert fake_telegram.requests == []


def test_docs_list_every_rule_and_command():
    docs = DOCS.read_text(encoding="utf-8")
    for rule in monitoring.RULES:
        assert f"`{rule}`" in docs
    assert "python -m app.monitoring test" in docs
    assert "python -m app.monitoring simulate" in docs
