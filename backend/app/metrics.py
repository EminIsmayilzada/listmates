"""Small in-memory event counters for monitoring (app/monitoring.py reads them).

    metrics.record("ai_failure")
    metrics.count("ai_failure", minutes=10)  # how many in the last 10 minutes

Counts live in this process only and are lost on restart; that is enough for alerts.
Thread-safe: the scheduler and the request handlers may record at the same time.
"""
import threading
import time
from collections import defaultdict, deque

# Events older than this are dropped, so memory stays small. count() cannot look further back.
KEEP_SECONDS = 24 * 3600

_lock = threading.Lock()
_events: dict[str, deque[float]] = defaultdict(deque)


def _drop_old(times: deque[float], now: float) -> None:
    while times and times[0] <= now - KEEP_SECONDS:
        times.popleft()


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


def reset() -> None:
    """Forget every event. Used by the tests."""
    with _lock:
        _events.clear()
