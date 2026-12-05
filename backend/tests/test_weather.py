"""GET /api/v1/weather and app/weather.py (issue #20).

Open-Meteo is faked with an httpx2 MockTransport (FakeOpenMeteo): no internet. "Today" is fixed at
2026-12-05 (Baku), and the cache clock is a number the tests move on.
"""
from datetime import date, timedelta

import httpx2
import pytest

from app import dates, weather
from conftest import auth

URL = "/api/v1/weather"
TODAY = date(2026, 12, 5)
CODES = [0, 1, 3, 45, 53, 63, 73, 95, 2, 61, 80, 85, 99, 51, 77, 48]  # one per forecast day


def open_meteo_body(start: date = TODAY, codes: list = CODES) -> dict:
    """Open-Meteo's answer for daily=weather_code,temperature_2m_max,temperature_2m_min."""
    days = [(start + timedelta(days=n)).isoformat() for n in range(len(codes))]
    return {
        "latitude": 40.4, "longitude": 49.875, "timezone": "Asia/Baku",
        "daily_units": {"time": "iso8601", "weather_code": "wmo code",
                        "temperature_2m_max": "°C", "temperature_2m_min": "°C"},
        "daily": {
            "time": days,
            "weather_code": codes,
            "temperature_2m_max": [10.0 + n for n in range(len(codes))],
            "temperature_2m_min": [2.5 + n for n in range(len(codes))],
        },
    }


class FakeOpenMeteo:
    def __init__(self, status: int = 200, body=None, offline: bool = False):
        self.status = status
        self.body = open_meteo_body() if body is None else body
        self.offline = offline
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.offline:
            raise httpx2.ConnectTimeout("Open-Meteo is down", request=request)
        if isinstance(self.body, bytes):
            return httpx2.Response(self.status, content=self.body)
        return httpx2.Response(self.status, json=self.body)


@pytest.fixture
def now(monkeypatch):
    """The cache clock, in seconds; tests add to now["t"]."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(weather, "clock", lambda: clock["t"])
    monkeypatch.setattr(dates, "today_in_baku", lambda: TODAY)
    return clock


@pytest.fixture
def open_meteo(monkeypatch, now):
    fake = FakeOpenMeteo()
    monkeypatch.setattr(weather, "_make_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    return fake


# --- The request to Open-Meteo ----------------------------------------------------------------

def test_asks_open_meteo_for_baku_for_16_days(client, open_meteo):
    assert client.get(URL, headers=auth("a")).status_code == 200
    (request,) = open_meteo.requests
    assert str(request.url).startswith("https://api.open-meteo.com/v1/forecast?")
    params = request.url.params
    assert params["latitude"] == "40.41" and params["longitude"] == "49.87"
    assert params["daily"] == "weather_code,temperature_2m_max,temperature_2m_min"
    assert params["timezone"] == "Asia/Baku"
    assert params["forecast_days"] == "16"
    assert "apikey" not in str(request.url).lower()


# --- Without date: today and the next 3 days --------------------------------------------------

def test_without_date_gives_today_and_the_next_3_days(client, open_meteo):
    response = client.get(URL, headers=auth("a"))
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Weather for 4 days in Baku."
    assert body["data"] == [
        {"date": "2026-12-05", "weatherCode": 0, "label": "Clear", "icon": "sun", "tempMax": 10.0, "tempMin": 2.5},
        {"date": "2026-12-06", "weatherCode": 1, "label": "Mainly clear", "icon": "cloud-sun",
         "tempMax": 11.0, "tempMin": 3.5},
        {"date": "2026-12-07", "weatherCode": 3, "label": "Overcast", "icon": "cloud", "tempMax": 12.0, "tempMin": 4.5},
        {"date": "2026-12-08", "weatherCode": 45, "label": "Fog", "icon": "fog", "tempMax": 13.0, "tempMin": 5.5},
    ]


def test_days_gives_the_whole_forecast_in_one_request(client, open_meteo):
    """The frontend asks for days=16 once and uses it for the widget and every task's icon."""
    data = client.get(URL, params={"days": "16"}, headers=auth("a")).json()["data"]
    assert [day["date"] for day in data] == [(TODAY + timedelta(days=n)).isoformat() for n in range(16)]
    assert {day["icon"] for day in data} == set(weather.ICONS)
    assert client.get(URL, params={"days": "1"}, headers=auth("a")).json()["message"] == "Weather for 1 day in Baku."


def test_days_before_today_are_left_out(client, open_meteo, now, monkeypatch):
    """A forecast fetched before midnight still starts at today after it (it is cached for 3 hours)."""
    client.get(URL, headers=auth("a"))
    monkeypatch.setattr(dates, "today_in_baku", lambda: TODAY + timedelta(days=1))
    data = client.get(URL, headers=auth("a")).json()["data"]
    assert [day["date"] for day in data] == ["2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"]
    assert len(open_meteo.requests) == 1


# --- With date ---------------------------------------------------------------------------------

def test_a_date_in_the_forecast(client, open_meteo):
    response = client.get(URL, params={"date": "2026-12-12"}, headers=auth("b"))
    assert response.status_code == 200
    assert response.json()["message"] == "Weather for 2026-12-12."
    assert response.json()["data"] == {"date": "2026-12-12", "weatherCode": 95, "label": "Thunderstorm",
                                       "icon": "storm", "tempMax": 17.0, "tempMin": 9.5}


@pytest.mark.parametrize("day", ["2026-12-04", "2026-12-21", "2027-06-01", "2020-01-01"])
def test_a_date_outside_the_forecast_is_null(client, open_meteo, day):
    response = client.get(URL, params={"date": day}, headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"] is None
    assert response.json()["message"] == f"{day} is not in the 16-day forecast."


def test_last_forecast_day_is_found_and_the_day_after_is_not(client, open_meteo):
    assert client.get(URL, params={"date": "2026-12-20"}, headers=auth("a")).json()["data"]["date"] == "2026-12-20"
    assert client.get(URL, params={"date": "2026-12-21"}, headers=auth("a")).json()["data"] is None


def test_a_date_outside_the_forecast_does_not_need_open_meteo(client, now, monkeypatch):
    """Past days and days after the 16 are null even when Open-Meteo is down."""
    fake = FakeOpenMeteo(offline=True)
    monkeypatch.setattr(weather, "_make_client", lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    for day in ("2026-12-04", "2026-12-21"):
        response = client.get(URL, params={"date": day}, headers=auth("a"))
        assert response.status_code == 200 and response.json()["data"] is None
    assert fake.requests == []


def test_a_day_open_meteo_left_out_is_null(client, monkeypatch, now):
    body = open_meteo_body(codes=[0, 1, None, 3])  # no weather code for 2026-12-07
    fake = FakeOpenMeteo(body=body)
    monkeypatch.setattr(weather, "_make_client", lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    assert client.get(URL, params={"date": "2026-12-07"}, headers=auth("a")).json()["data"] is None
    data = client.get(URL, headers=auth("a")).json()["data"]
    assert [day["date"] for day in data] == ["2026-12-05", "2026-12-06", "2026-12-08"]


# --- The cache ---------------------------------------------------------------------------------

def test_forecast_is_cached_for_3_hours(client, open_meteo, now):
    for who in ("a", "b", "admin"):
        assert client.get(URL, headers=auth(who)).status_code == 200
    client.get(URL, params={"date": "2026-12-10"}, headers=auth("a"))
    client.get(URL, params={"days": "16"}, headers=auth("a"))
    assert len(open_meteo.requests) == 1

    now["t"] += 3 * 60 * 60 - 1
    client.get(URL, headers=auth("a"))
    assert len(open_meteo.requests) == 1

    now["t"] += 1  # exactly 3 hours old: asked again
    open_meteo.body = open_meteo_body(codes=[65] * 16)
    assert client.get(URL, headers=auth("a")).json()["data"][0]["label"] == "Heavy rain"
    assert len(open_meteo.requests) == 2


def test_a_failure_is_not_cached(client, open_meteo):
    open_meteo.offline = True
    assert client.get(URL, headers=auth("a")).status_code == 503
    open_meteo.offline = False
    assert client.get(URL, headers=auth("a")).status_code == 200
    assert len(open_meteo.requests) == 2


# --- Open-Meteo down: 503 WEATHER_UNAVAILABLE --------------------------------------------------

def check_unavailable(response):
    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "WEATHER_UNAVAILABLE"
    assert "api.open-meteo.com" not in response.text


def test_open_meteo_offline_is_503(client, open_meteo):
    open_meteo.offline = True
    check_unavailable(client.get(URL, headers=auth("a")))
    check_unavailable(client.get(URL, params={"date": "2026-12-06"}, headers=auth("a")))


def test_offline_by_default_in_tests(client, now):
    """conftest.py makes Open-Meteo unreachable unless a test fakes it."""
    check_unavailable(client.get(URL, headers=auth("a")))


@pytest.mark.parametrize("status", [400, 429, 500, 502])
def test_an_open_meteo_error_status_is_503(client, open_meteo, status):
    open_meteo.status, open_meteo.body = status, {"error": True, "reason": "something"}
    check_unavailable(client.get(URL, headers=auth("a")))


@pytest.mark.parametrize("body", [
    b"not json",
    {"daily": None},
    {"hourly": {}},
    {"daily": {"time": ["2026-12-05"], "weather_code": [0], "temperature_2m_max": [1.0]}},
    {"daily": {"time": ["2026-12-05", "2026-12-06"], "weather_code": [0],
               "temperature_2m_max": [1.0], "temperature_2m_min": [0.0]}},
    {"daily": {"time": ["05.12.2026"], "weather_code": [0], "temperature_2m_max": [1.0],
               "temperature_2m_min": [0.0]}},
    {"daily": {"time": ["2026-12-05"], "weather_code": ["rain"], "temperature_2m_max": [1.0],
               "temperature_2m_min": [0.0]}},
    {"daily": {"time": ["2026-12-05"], "weather_code": [0], "temperature_2m_max": ["warm"],
               "temperature_2m_min": [0.0]}},
    {"daily": {"time": "2026-12-05", "weather_code": 0, "temperature_2m_max": 1, "temperature_2m_min": 0}},
])
def test_an_answer_we_cannot_read_is_503(client, open_meteo, body):
    open_meteo.body = body
    check_unavailable(client.get(URL, headers=auth("a")))


def test_missing_temperatures_are_null(client, monkeypatch, now):
    body = open_meteo_body(codes=[0, 2])
    body["daily"]["temperature_2m_max"][1] = None
    body["daily"]["temperature_2m_min"] = [-3, None]  # whole numbers are fine too
    fake = FakeOpenMeteo(body=body)
    monkeypatch.setattr(weather, "_make_client", lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)))
    data = client.get(URL, headers=auth("a")).json()["data"]
    assert [(day["tempMax"], day["tempMin"]) for day in data] == [(10.0, -3.0), (None, None)]


# --- WMO codes ---------------------------------------------------------------------------------

@pytest.mark.parametrize("code, label, icon", [
    (0, "Clear", "sun"), (1, "Mainly clear", "cloud-sun"), (2, "Partly cloudy", "cloud-sun"),
    (3, "Overcast", "cloud"), (45, "Fog", "fog"), (48, "Icy fog", "fog"),
    (51, "Light drizzle", "drizzle"), (57, "Freezing drizzle", "drizzle"),
    (61, "Light rain", "rain"), (67, "Freezing rain", "rain"), (82, "Heavy showers", "rain"),
    (71, "Light snow", "snow"), (77, "Snow grains", "snow"), (86, "Heavy snow showers", "snow"),
    (95, "Thunderstorm", "storm"), (99, "Thunderstorm, hail", "storm"),
    (4, "Unknown", "cloud"), (100, "Unknown", "cloud"),
])
def test_wmo_codes(code, label, icon):
    assert weather.describe(code) == (label, icon)


def test_every_code_has_one_of_the_eight_icons():
    assert {icon for _, icon in weather.WMO_CODES.values()} == set(weather.ICONS)
    assert all(0 < len(label) <= 20 for label, _ in weather.WMO_CODES.values())


# --- Order of checks: 401, then 400 ------------------------------------------------------------

def test_needs_sign_in(client, open_meteo):
    response = client.get(URL)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
    assert client.get(URL, params={"date": "nonsense"}).status_code == 401  # 401 before 400
    assert open_meteo.requests == []


@pytest.mark.parametrize("day", ["2026-13-01", "2026-02-30", "05-12-2026", "2026-12-5", "today", "",
                                 "2026-12-05T00:00", "２０２６-12-05"])
def test_bad_date_is_400(client, open_meteo, day):
    response = client.get(URL, params={"date": day}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == [
        {"field": "date", "message": "date must be a real day like 2026-12-05."}]
    assert open_meteo.requests == []


@pytest.mark.parametrize("days", ["0", "17", "-1", "4.5", "four", "", "²", "007"])
def test_bad_days_is_400(client, open_meteo, days):
    response = client.get(URL, params={"days": days}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [
        {"field": "days", "message": "days must be a whole number from 1 to 16."}]
    assert open_meteo.requests == []


def test_date_and_days_together_is_400(client, open_meteo):
    response = client.get(URL, params={"date": "2026-12-06", "days": "4"}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "days", "message": "Send date or days, not both."}]


def test_is_in_the_openapi_schema(client):
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/weather"]["get"]
    assert {parameter["name"] for parameter in operation["parameters"]} == {"date", "days"}
