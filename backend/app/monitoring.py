"""Monitoring with Telegram alerts (issue #24). docs/monitoring.md explains it for people.

app/scheduler.py runs run_checks() every minute (never in the tests). Each check pings MongoDB,
reads the counters in app/metrics.py, counts completed tasks in MongoDB, and looks at six rules:

    rule             alerts when
    mongodb          ping_db() failed 2 checks in a row
    server_errors    more than 10 responses with status 5xx in the last 5 minutes
    slow_responses   the average response time in the last 5 minutes is over 3 s (at least 20 requests)
    ai_failures      more than 10% of the AI calls in the last hour failed (at least 10 calls)
    google_refresh   3 or more Google token refreshes failed in the last 10 minutes
    tasks_completed  no task was completed in the last 24 hours, though some were in the 7 days before
                     (a business rule; read from activity_events in MongoDB, so a restart doesn't reset it)

A rule sends "[ALERT] ..." at most once per 15 minutes (tasks_completed: once per 6 hours), so again
after that if it is still bad, and "[RECOVERED] ..." at the first check where it is fine again. Every message says which
rule, the numbers, the time in Baku and APP_ENV. It goes to the log and to Telegram (app/telegram.py).

By hand, with the real backend/.env (never in the tests):

    python -m app.monitoring test               one "[TEST] ListMates monitoring works" message
    python -m app.monitoring simulate <rule>    made-up numbers through the rule's real code: its real
                                                alert, then its [RECOVERED] message
"""
import argparse
import asyncio
import logging
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app import db, metrics, store, telegram
from app.config import TIMEZONE, settings

logger = logging.getLogger("listmates")

COOLDOWN_SECONDS = 15 * 60  # at most one alert per rule in this time (unless the rule says otherwise)

DB_FAILED_PINGS = 2  # in a row
SERVER_ERRORS_LIMIT, SERVER_ERRORS_MINUTES = 10, 5  # alert above the limit
SLOW_AVERAGE_SECONDS, SLOW_MIN_REQUESTS, SLOW_MINUTES = 3.0, 20, 5
AI_FAILURE_RATE, AI_MIN_CALLS, AI_MINUTES = 0.10, 10, 60
GOOGLE_REFRESH_FAILURES, GOOGLE_MINUTES = 3, 10  # alert at this many
TASKS_ALERT_AT, TASKS_HOURS, TASKS_HISTORY_DAYS = 0, 24, 7  # alert at 0 in 24 h, if any in the 7 days before
TASKS_COOLDOWN_SECONDS = 6 * 60 * 60  # a quiet day changes slowly: remind every 6 hours, not 15 minutes

TEST_MESSAGE = "[TEST] ListMates monitoring works"


@dataclass
class Reading:
    """What one rule saw in one check."""
    bad: bool
    numbers: str  # one line for the message, e.g. "Responses with status 5xx in the last 5 minutes: 12 ..."


@dataclass
class Rule:
    name: str
    alert: str  # the message starts "[ALERT] <alert>"
    recovered: str  # ... or "[RECOVERED] <recovered>"
    description: str  # for --help and docs/monitoring.md
    window_minutes: int  # how far back it looks (simulate waits this long before the recovery)
    read: Callable[["Monitor", float], Awaitable[Reading]]
    cooldown_seconds: int = COOLDOWN_SECONDS  # at most one [ALERT] in this time


# --- The rules ------------------------------------------------------------------------------------

async def _read_mongodb(monitor: "Monitor", now: float) -> Reading:
    try:
        await monitor.ping()
    except Exception as error:  # any failure, including the timeout in ping_db
        monitor.failed_pings += 1
        monitor.last_ping_error = type(error).__name__
    else:
        monitor.failed_pings = 0
    if monitor.failed_pings == 0:
        return Reading(False, "The database answered the ping.")
    return Reading(monitor.failed_pings >= DB_FAILED_PINGS,
                   f"Failed pings in a row: {monitor.failed_pings} (alert at {DB_FAILED_PINGS}). "
                   f"Last error: {monitor.last_ping_error}.")


async def _read_server_errors(monitor: "Monitor", now: float) -> Reading:
    errors = metrics.count(metrics.SERVER_ERRORS, minutes=SERVER_ERRORS_MINUTES, now=now)
    return Reading(errors > SERVER_ERRORS_LIMIT,
                   f"Responses with status 5xx in the last {SERVER_ERRORS_MINUTES} minutes: {errors} "
                   f"(alert above {SERVER_ERRORS_LIMIT}).")


async def _read_slow_responses(monitor: "Monitor", now: float) -> Reading:
    requests, total_seconds = metrics.summary(metrics.REQUEST_SECONDS, minutes=SLOW_MINUTES, now=now)
    average = total_seconds / requests if requests else 0.0
    return Reading(requests >= SLOW_MIN_REQUESTS and average > SLOW_AVERAGE_SECONDS,
                   f"Average response time in the last {SLOW_MINUTES} minutes: {average:.2f} s over "
                   f"{requests} requests (alert above {SLOW_AVERAGE_SECONDS:g} s with at least "
                   f"{SLOW_MIN_REQUESTS} requests).")


async def _read_ai_failures(monitor: "Monitor", now: float) -> Reading:
    """An answer that came back but could not be used records ai_success, ai_failure and ai_unusable
    (app/reports.py, app/routes/ai.py): it is one call, and it failed."""
    successes = metrics.count("ai_success", minutes=AI_MINUTES, now=now)
    failures = metrics.count("ai_failure", minutes=AI_MINUTES, now=now)
    unusable = metrics.count("ai_unusable", minutes=AI_MINUTES, now=now)
    calls = max(successes + failures - unusable, 0)
    failures = min(failures, calls)
    rate = failures / calls if calls else 0.0
    return Reading(calls >= AI_MIN_CALLS and rate > AI_FAILURE_RATE,
                   f"Failed AI calls in the last hour: {failures} of {calls} ({rate:.1%}; alert above "
                   f"{AI_FAILURE_RATE:.0%} with at least {AI_MIN_CALLS} calls).")


async def _read_google_refresh(monitor: "Monitor", now: float) -> Reading:
    failed = metrics.count("google_refresh_failed", minutes=GOOGLE_MINUTES, now=now)
    return Reading(failed >= GOOGLE_REFRESH_FAILURES,
                   f"Failed Google token refreshes in the last {GOOGLE_MINUTES} minutes: {failed} "
                   f"(alert at {GOOGLE_REFRESH_FAILURES}).")


async def _read_tasks_completed(monitor: "Monitor", now: float) -> Reading:
    """From MongoDB, not app/metrics.py: completions are rare enough that a restart must not reset
    them. A database that never had completions (new, or a test server) never alerts."""
    end = monitor.wall_clock().astimezone(timezone.utc)
    start = end - timedelta(hours=TASKS_HOURS)
    recent = await monitor.count_activity("task_completed", start, end)
    before = await monitor.count_activity("task_completed", start - timedelta(days=TASKS_HISTORY_DAYS), start)
    return Reading(recent <= TASKS_ALERT_AT and before > 0,
                   f"Tasks completed in the last {TASKS_HOURS} hours: {recent} (alert at {TASKS_ALERT_AT}; "
                   f"{before} completions in the {TASKS_HISTORY_DAYS} days before).")


RULES: dict[str, Rule] = {rule.name: rule for rule in [
    Rule("mongodb", "MongoDB is unreachable", "MongoDB is reachable again",
         f"MongoDB ping fails {DB_FAILED_PINGS} checks in a row", 0, _read_mongodb),
    Rule("server_errors", "Too many server errors", "Server errors are back to normal",
         f"more than {SERVER_ERRORS_LIMIT} responses with 5xx in {SERVER_ERRORS_MINUTES} minutes",
         SERVER_ERRORS_MINUTES, _read_server_errors),
    Rule("slow_responses", "Responses are slow", "Response times are back to normal",
         f"average response time over {SLOW_AVERAGE_SECONDS:g} s in {SLOW_MINUTES} minutes "
         f"(at least {SLOW_MIN_REQUESTS} requests)", SLOW_MINUTES, _read_slow_responses),
    Rule("ai_failures", "AI calls are failing", "AI calls are working again",
         f"more than {AI_FAILURE_RATE:.0%} of AI calls failed in 1 hour (at least {AI_MIN_CALLS} calls)",
         AI_MINUTES, _read_ai_failures),
    Rule("google_refresh", "Google token refresh is failing", "Google token refresh is working again",
         f"{GOOGLE_REFRESH_FAILURES} or more failed Google token refreshes in {GOOGLE_MINUTES} minutes",
         GOOGLE_MINUTES, _read_google_refresh),
    Rule("tasks_completed", f"No tasks were completed in the last {TASKS_HOURS} hours",
         "Tasks are being completed again",
         f"no task completed in {TASKS_HOURS} hours, though some were in the {TASKS_HISTORY_DAYS} days "
         f"before (reminds every {TASKS_COOLDOWN_SECONDS // 3600} hours)",
         TASKS_HOURS * 60, _read_tasks_completed, cooldown_seconds=TASKS_COOLDOWN_SECONDS),
]}


# --- Deciding and sending -------------------------------------------------------------------------

@dataclass
class _RuleState:
    firing: bool = False  # an [ALERT] was sent and no [RECOVERED] yet
    last_alert_at: float | None = None  # clock() of the last [ALERT]


def _baku_time(wall_clock: Callable[[], datetime]) -> str:
    return wall_clock().astimezone(TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")


def build_test_message(wall_clock: Callable[[], datetime] | None = None) -> str:
    wall_clock = wall_clock or (lambda: datetime.now(TIMEZONE))
    return "\n".join([TEST_MESSAGE, f"Time: {_baku_time(wall_clock)} (Baku)", f"Environment: {settings.APP_ENV}"])


class Monitor:
    """Runs the rules and remembers, per rule, whether it is alerting and when it last alerted.

    Everything outside can be replaced, for the tests and for `simulate`:
    send(text) -> bool (Telegram), ping() (MongoDB), clock() (seconds, like time.monotonic),
    wall_clock() (an aware datetime for the message and the tasks_completed window) and
    count_activity(type, start, end) -> int (activity_events in MongoDB).
    """

    def __init__(self, rules: list[str] | None = None, *,
                 send: Callable[[str], Awaitable[bool]] | None = None,
                 ping: Callable[[], Awaitable[None]] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 wall_clock: Callable[[], datetime] | None = None,
                 count_activity: Callable[[str, datetime, datetime], Awaitable[int]] | None = None):
        self.rules = [RULES[name] for name in (rules if rules is not None else RULES)]
        # Looked up at call time, so tests can replace telegram._make_client or db.ping_db.
        self.send = send or (lambda text: telegram.send_message(text))
        self.ping = ping or (lambda: db.ping_db())
        self.count_activity = count_activity or (lambda type, start, end: store.count_activity(type, start, end))
        self.clock = clock
        self.wall_clock = wall_clock or (lambda: datetime.now(TIMEZONE))
        self.failed_pings = 0
        self.last_ping_error = ""
        self._states = {rule.name: _RuleState() for rule in self.rules}

    async def check(self) -> list[str]:
        """Look at every rule once and send what needs sending. Returns those messages. Never raises."""
        now = self.clock()
        messages = []
        for rule in self.rules:
            try:
                reading = await rule.read(self, now)
            except Exception as error:  # one broken rule must not stop the others
                logger.warning("Monitoring rule %s could not run (%s)", rule.name, type(error).__name__)
                continue
            message = self._decide(rule, reading, now)
            if message is not None:
                messages.append(message)
                await self._deliver(message)
        return messages

    def _decide(self, rule: Rule, reading: Reading, now: float) -> str | None:
        state = self._states[rule.name]
        if reading.bad:
            if state.last_alert_at is not None and now - state.last_alert_at < rule.cooldown_seconds:
                return None  # alerted less than 15 minutes (tasks_completed: 6 hours) ago
            state.firing, state.last_alert_at = True, now
            return self._message(f"[ALERT] {rule.alert}", rule, reading)
        if state.firing:
            state.firing = False
            return self._message(f"[RECOVERED] {rule.recovered}", rule, reading)
        return None

    def _message(self, title: str, rule: Rule, reading: Reading) -> str:
        return "\n".join([title, f"Rule: {rule.name}", reading.numbers,
                          f"Time: {_baku_time(self.wall_clock)} (Baku)", f"Environment: {settings.APP_ENV}"])

    async def _deliver(self, message: str) -> None:
        first_line = message.split("\n", 1)[0]
        if first_line.startswith("[ALERT]"):
            logger.warning("Monitoring: %s", first_line)
        else:
            logger.info("Monitoring: %s", first_line)
        try:
            await self.send(message)
        except Exception as error:  # telegram.send_message never raises, but a replacement might
            logger.warning("Monitoring message not sent (%s)", type(error).__name__)


monitor = Monitor()  # the one the scheduler uses


async def run_checks() -> None:
    """The job app/scheduler.py runs every minute."""
    await monitor.check()


# --- Checking it by hand: python -m app.monitoring ------------------------------------------------

class SimulatedOutage(Exception):
    """What the fake ping raises in `simulate mongodb` (so the message says it was simulated)."""


class _FakeClock:
    def __init__(self, start: float = 1_000_000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _requests(now: float, how_many: int, seconds: float, status: int = 200) -> None:
    for _ in range(how_many):
        metrics.record_request(status, seconds, now)


@dataclass
class _Simulation:
    """What `simulate` makes up: the fake clock, and the completed tasks the fake MongoDB holds."""
    clock: _FakeClock
    wall: datetime  # "now" for the tasks_completed window (the real time, so messages show it)
    completions: list[datetime] = field(default_factory=list)

    @property
    def now(self) -> float:
        return self.clock()

    async def count_activity(self, type: str, start: datetime, end: datetime) -> int:
        return sum(1 for moment in self.completions if start <= moment < end) if type == "task_completed" else 0


def _ai_bad(sim: _Simulation) -> None:
    for _ in range(9):
        metrics.record("ai_success", sim.now)
    for _ in range(3):
        metrics.record("ai_failure", sim.now)
    for name in ("ai_success", "ai_failure", "ai_unusable"):  # one answer that could not be used
        metrics.record(name, sim.now)


def _ai_good(sim: _Simulation) -> None:
    for _ in range(12):
        metrics.record("ai_success", sim.now)


def _google_bad(sim: _Simulation) -> None:
    for _ in range(GOOGLE_REFRESH_FAILURES):
        metrics.record("google_refresh_failed", sim.now)


def _tasks_quiet_day(sim: _Simulation) -> None:
    """14 completions spread over the 7 days before the last 24 hours, none since."""
    day_ago = sim.wall - timedelta(hours=TASKS_HOURS)
    sim.completions += [day_ago - timedelta(hours=11 * number) for number in range(1, 15)]


def _tasks_completed_again(sim: _Simulation) -> None:
    sim.completions.append(sim.wall - timedelta(minutes=1))


def _nothing(sim: _Simulation) -> None:
    pass


# rule -> (numbers that break it, numbers after its window has passed). mongodb uses the fake ping.
SIMULATIONS: dict[str, tuple[Callable[[_Simulation], None], Callable[[_Simulation], None]]] = {
    "mongodb": (_nothing, _nothing),
    "server_errors": (lambda sim: _requests(sim.now, SERVER_ERRORS_LIMIT + 2, 0.05, status=500),
                      lambda sim: _requests(sim.now, 30, 0.05)),
    "slow_responses": (lambda sim: _requests(sim.now, SLOW_MIN_REQUESTS + 5, 4.2),
                       lambda sim: _requests(sim.now, SLOW_MIN_REQUESTS + 5, 0.2)),
    "ai_failures": (_ai_bad, _ai_good),
    "google_refresh": (_google_bad, _nothing),
    "tasks_completed": (_tasks_quiet_day, _tasks_completed_again),
}


async def simulate(rule_name: str, send: Callable[[str], Awaitable[bool]] | None = None) -> list[str]:
    """Made-up numbers for one rule through its real code, on a fake clock: first the alert, then
    (after the rule's window has passed) the recovery. Returns the messages. Clears app/metrics.py,
    so it is only for the command line, never inside the running server. MongoDB is never used: the
    ping and the activity counts are fake."""
    clock = _FakeClock()
    database = {"up": False}

    async def fake_ping() -> None:
        if not database["up"]:
            raise SimulatedOutage()

    wall = datetime.now(TIMEZONE)
    sim = _Simulation(clock, wall)
    simulated = Monitor([rule_name], send=send, ping=fake_ping, clock=clock, wall_clock=lambda: wall,
                        count_activity=sim.count_activity)
    break_it, fix_it = SIMULATIONS[rule_name]
    metrics.reset()
    try:
        messages: list[str] = []
        break_it(sim)
        for _ in range(DB_FAILED_PINGS):  # one check a minute until it alerts (mongodb needs 2)
            messages += await simulated.check()
            if messages:
                break
            clock.advance(60)
        clock.advance(RULES[rule_name].window_minutes * 60 + 60)
        database["up"] = True
        fix_it(sim)
        messages += await simulated.check()
        return messages
    finally:
        metrics.reset()


def _parser() -> argparse.ArgumentParser:
    rule_lines = "\n".join(f"  {rule.name:<16} {rule.description}" for rule in RULES.values())
    parser = argparse.ArgumentParser(
        prog="python -m app.monitoring",
        description="Check the Telegram alerts by hand. Uses TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID "
                    "from backend/.env (see docs/monitoring.md).",
        epilog=f"rules (for simulate):\n{rule_lines}",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True, metavar="{test,simulate}")
    commands.add_parser("test", help=f'send one "{TEST_MESSAGE}" message')
    simulate_parser = commands.add_parser(
        "simulate", help="send a rule's real [ALERT] message, then its [RECOVERED] message",
        description="Feed made-up numbers for one rule through the real rule code, so its real "
                    "[ALERT] message is sent, then its [RECOVERED] message.",
        epilog=f"rules:\n{rule_lines}", formatter_class=argparse.RawDescriptionHelpFormatter)
    simulate_parser.add_argument("rule", choices=list(RULES), help="which rule (see below)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not telegram.is_configured():
        print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in backend/.env first (see docs/monitoring.md).",
              file=sys.stderr)
        return 1

    results: list[bool] = []

    async def send_and_show(text: str) -> bool:
        sent = await telegram.send_message(text)
        results.append(sent)
        print(("Sent:" if sent else "NOT sent (see the warning above):") + "\n" + text + "\n")
        return sent

    if args.command == "test":
        asyncio.run(send_and_show(build_test_message()))
    else:
        asyncio.run(simulate(args.rule, send=send_and_show))
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
