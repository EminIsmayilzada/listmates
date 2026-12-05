"""Small in-memory counters for monitoring (app/monitoring.py reads them).

    metrics.record("ai_failure")
    metrics.count("ai_failure", minutes=10)              # how many in the last 10 minutes

    metrics.observe("http_request_seconds", 0.12)        # an event with a number
    metrics.summary("http_request_seconds", minutes=5)   # (how many, their sum) in the last 5 minutes

Every request is recorded by RequestMetricsMiddleware (added in app/main.py): its duration as
"http_request_seconds", and "http_5xx" when the status is 500 or more.

Counts live in this process only and are lost on restart; that is enough for alerts.
Thread-safe: the scheduler and the request handlers may record at the same time.
"""
import threading
import time
from collections import defaultdict, deque

# Events older than this are dropped, so memory stays small. count() cannot look further back.
KEEP_SECONDS = 24 * 3600
# Observed numbers (one per request) are kept for 1 hour only: there can be many of them.
KEEP_OBSERVED_SECONDS = 3600

REQUEST_SECONDS = "http_request_seconds"
SERVER_ERRORS = "http_5xx"

_lock = threading.Lock()
_events: dict[str, deque[float]] = defaultdict(deque)
_observed: dict[str, deque[tuple[float, float]]] = defaultdict(deque)


def _drop_old(times: deque[float], now: float) -> None:
    while times and times[0] <= now - KEEP_SECONDS:
        times.popleft()


def _drop_old_observed(values: deque[tuple[float, float]], now: float) -> None:
    while values and values[0][0] <= now - KEEP_OBSERVED_SECONDS:
        values.popleft()


def record(name: str, now: float | None = None) -> None:
    """Count one event called `name` (e.g. "ai_success"). `now` is for tests."""
    now = time.monotonic() if now is None else now
    with _lock:
        times = _events[name]
        times.append(now)
        _drop_old(times, now)


def count(name: str, minutes: float, now: float | None = None) -> int:
    """How many `name` events happened in the last `minutes` minutes (at most 24 hours)."""
    now = time.monotonic() if now is None else now
    since = now - minutes * 60
    with _lock:
        times = _events.get(name)
        if not times:
            return 0
        _drop_old(times, now)
        # Times are in order, so count from the newest end until one is too old.
        total = 0
        for moment in reversed(times):
            if moment <= since:
                break
            total += 1
        return total


def observe(name: str, value: float, now: float | None = None) -> None:
    """Record one event with a number, e.g. a request and how many seconds it took."""
    now = time.monotonic() if now is None else now
    with _lock:
        values = _observed[name]
        values.append((now, value))
        _drop_old_observed(values, now)


def summary(name: str, minutes: float, now: float | None = None) -> tuple[int, float]:
    """(how many, sum of their numbers) for `name` in the last `minutes` minutes (at most 1 hour)."""
    now = time.monotonic() if now is None else now
    since = now - minutes * 60
    with _lock:
        values = _observed.get(name)
        if not values:
            return 0, 0.0
        _drop_old_observed(values, now)
        how_many, total = 0, 0.0
        for moment, value in reversed(values):
            if moment <= since:
                break
            how_many += 1
            total += value
        return how_many, total


def record_request(status: int, seconds: float, now: float | None = None) -> None:
    """One finished HTTP request: its duration, and a "http_5xx" event for a server error."""
    observe(REQUEST_SECONDS, seconds, now)
    if status >= 500:
        record(SERVER_ERRORS, now)


def reset() -> None:
    """Forget every event. Used by the tests."""
    with _lock:
        _events.clear()
        _observed.clear()


class RequestMetricsMiddleware:
    """Records every HTTP request's status code and duration (a plain ASGI middleware).

    The duration ends when the last byte of the response is sent, so background tasks that run
    after it (calendar sync, emails) do not count. A request that raised before it sent a response
    becomes the 500 the app answers, so it counts as a server error.
    """

    def __init__(self, app, clock=time.monotonic):
        self.app = app
        self.clock = clock

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = self.clock()
        status = 500
        done = False

        def finish() -> None:
            nonlocal done
            if not done:
                done = True
                now = self.clock()
                record_request(status, now - start, now)

        async def send_and_watch(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                finish()

        try:
            await self.app(scope, receive, send_and_watch)
        finally:
            finish()  # no full response was sent (an error, or the client went away)
