"""The weather forecast for Baku from Open-Meteo (issue #20). No API key is needed.

    days = await weather.get_forecast()   # [{"date": "2026-12-05", "label": "Rain", "icon": "rain", ...}, ...]

One request asks for 16 days. The answer is kept in memory for 3 hours, so all users share it and
Open-Meteo is asked at most about 8 times a day. Days before today (Baku time) are left out, so a
forecast fetched before midnight still starts at today after it.

Every problem (Open-Meteo down, slow, or an answer we can't read) raises WeatherUnavailable;
nothing is cached then, so the next request tries again. The tests replace _make_client, so they
never call Open-Meteo.
"""
import asyncio
import logging
import time
from datetime import date

import httpx2

from app import dates

logger = logging.getLogger("listmates")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
PARAMS = {
    "latitude": 40.41,
    "longitude": 49.87,  # Baku
    "daily": "weather_code,temperature_2m_max,temperature_2m_min",
    "timezone": "Asia/Baku",
    "forecast_days": 16,
}
LOCATION = "Baku"
FORECAST_DAYS = 16
CACHE_SECONDS = 3 * 60 * 60
TIMEOUT_SECONDS = 5

# WMO weather interpretation codes (the table at the end of https://open-meteo.com/en/docs):
# code -> (short label, icon). The icons are: sun, cloud-sun, cloud, fog, drizzle, rain, snow, storm.
WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Clear", "sun"),
    1: ("Mainly clear", "cloud-sun"),
    2: ("Partly cloudy", "cloud-sun"),
    3: ("Overcast", "cloud"),
    45: ("Fog", "fog"),
    48: ("Icy fog", "fog"),
    51: ("Light drizzle", "drizzle"),
    53: ("Drizzle", "drizzle"),
    55: ("Heavy drizzle", "drizzle"),
    56: ("Freezing drizzle", "drizzle"),
    57: ("Freezing drizzle", "drizzle"),
    61: ("Light rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"),
    67: ("Freezing rain", "rain"),
    71: ("Light snow", "snow"),
    73: ("Snow", "snow"),
    75: ("Heavy snow", "snow"),
    77: ("Snow grains", "snow"),
    80: ("Light showers", "rain"),
    81: ("Showers", "rain"),
    82: ("Heavy showers", "rain"),
    85: ("Snow showers", "snow"),
    86: ("Heavy snow showers", "snow"),
    95: ("Thunderstorm", "storm"),
    96: ("Thunderstorm, hail", "storm"),
    99: ("Thunderstorm, hail", "storm"),
}
UNKNOWN = ("Unknown", "cloud")
ICONS = ("sun", "cloud-sun", "cloud", "fog", "drizzle", "rain", "snow", "storm")


class WeatherUnavailable(Exception):
    """Open-Meteo did not answer, or its answer could not be read. Never holds a URL or a body."""


def describe(code: int) -> tuple[str, str]:
    """A WMO weather code as (label, icon); a code we don't know is ("Unknown", "cloud")."""
    return WMO_CODES.get(code, UNKNOWN)


# --- The cache --------------------------------------------------------------------------------

_cached: list[dict] | None = None
_cached_at = 0.0  # time.monotonic() of the fetch
_lock = asyncio.Lock()  # many users opening My lists at once still make one request


def clock() -> float:
    return time.monotonic()  # tests replace this to move 3 hours on


def clear_cache() -> None:
    global _cached, _cached_at, _lock
    _cached, _cached_at = None, 0.0
    _lock = asyncio.Lock()  # each test runs on its own event loop


def _fresh() -> bool:
    return _cached is not None and clock() - _cached_at < CACHE_SECONDS


# --- Open-Meteo -------------------------------------------------------------------------------

def _make_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=TIMEOUT_SECONDS)


def _number(value) -> float | None:
    """A temperature: a number, or None when Open-Meteo has no value for that day."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("temperature is not a number")
    return float(value)


def parse_forecast(body) -> list[dict]:
    """Open-Meteo's JSON ({"daily": {"time": [...], "weather_code": [...], ...}}) as a list of days.
    Days without a weather code are left out. Raises ValueError if the shape is wrong."""
    daily = body["daily"]
    days_, codes = daily["time"], daily["weather_code"]
    highs, lows = daily["temperature_2m_max"], daily["temperature_2m_min"]
    if not all(isinstance(column, list) for column in (days_, codes, highs, lows)):
        raise ValueError("daily columns are not lists")
    if not len(days_) == len(codes) == len(highs) == len(lows):
        raise ValueError("daily columns have different lengths")

    forecast = []
    for day, code, high, low in zip(days_, codes, highs, lows):
        date.fromisoformat(day)  # ValueError if it isn't YYYY-MM-DD
        if code is None:
            continue
        if isinstance(code, bool) or not isinstance(code, (int, float)):
            raise ValueError("weather_code is not a number")
        label, icon = describe(int(code))
        forecast.append({"date": day, "weatherCode": int(code), "label": label, "icon": icon,
                         "tempMax": _number(high), "tempMin": _number(low)})
    return forecast


async def _fetch() -> list[dict]:
    try:
        async with _make_client() as client:
            response = await client.get(FORECAST_URL, params=PARAMS)
    except Exception as error:
        logger.warning("Open-Meteo did not answer (%s)", type(error).__name__)
        raise WeatherUnavailable() from None
    if response.status_code != 200:
        logger.warning("Open-Meteo answered %s", response.status_code)
        raise WeatherUnavailable()
    try:
        return parse_forecast(response.json())
    except (ValueError, KeyError, TypeError):
        logger.warning("Open-Meteo sent a forecast we could not read")
        raise WeatherUnavailable() from None


async def _all_days() -> list[dict]:
    """The cached forecast, fetched again when it is 3 hours old."""
    global _cached, _cached_at
    if _fresh():
        return _cached
    async with _lock:
        if not _fresh():  # another request may have fetched it while this one waited
            _cached = await _fetch()
            _cached_at = clock()
    return _cached


async def get_forecast(days: int | None = None) -> list[dict]:
    """The forecast from today (Baku) on: every day Open-Meteo has, or the first `days` of them."""
    today = dates.today_in_baku().isoformat()
    upcoming = [day for day in await _all_days() if day["date"] >= today]
    return upcoming if days is None else upcoming[:days]


async def get_day(day: date) -> dict | None:
    """The forecast for one day, or None if it is not in the forecast (past, or too far ahead)."""
    offset = (day - dates.today_in_baku()).days
    if not 0 <= offset < FORECAST_DAYS:
        return None  # known without asking Open-Meteo, so this works even when it is down
    wanted = day.isoformat()
    return next((found for found in await get_forecast() if found["date"] == wanted), None)
