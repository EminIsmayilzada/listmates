"""GET /api/v1/weather: the weather forecast for Baku from Open-Meteo (issue #20)."""
import re
from datetime import date

from fastapi import APIRouter, Depends, Query

from app import weather
from app.auth import get_current_user
from app.envelope import success, validation_error, weather_unavailable
from app.validation import DATE_PATTERN

router = APIRouter(prefix="/api/v1/weather", tags=["weather"])

DEFAULT_DAYS = 4  # today and the next 3 days
DATE_MESSAGE = "date must be a real day like 2026-12-05."
DAYS_MESSAGE = f"days must be a whole number from 1 to {weather.FORECAST_DAYS}."


def check_weather_query(day: str | None, days: str | None) -> tuple[date | None, int]:
    """(the day asked for or None, how many days to return)."""
    details = []
    parsed_day = None
    if day is not None:
        try:
            if not DATE_PATTERN.match(day):
                raise ValueError
            parsed_day = date.fromisoformat(day)
        except ValueError:
            details.append({"field": "date", "message": DATE_MESSAGE})
    count = DEFAULT_DAYS
    if days is not None:
        if re.fullmatch(r"[0-9]{1,2}", days) and 1 <= int(days) <= weather.FORECAST_DAYS:
            count = int(days)
        else:
            details.append({"field": "days", "message": DAYS_MESSAGE})
    if day is not None and days is not None:
        details.append({"field": "days", "message": "Send date or days, not both."})
    if details:
        raise validation_error(details)
    return parsed_day, count


@router.get("", summary="The weather forecast for Baku (Open-Meteo)")
async def get_weather(
    user: dict = Depends(get_current_user),
    day: str | None = Query(None, alias="date", description="YYYY-MM-DD. That day's forecast, or null if it "
                                                            "is not in the 16-day forecast."),
    days: str | None = Query(None, description=f"Without date: how many days from today, 1 to "
                                               f"{weather.FORECAST_DAYS}. Default {DEFAULT_DAYS}."),
):
    parsed_day, count = check_weather_query(day, days)
    try:
        if parsed_day is not None:
            found = await weather.get_day(parsed_day)
            message = f"Weather for {day}." if found else f"{day} is not in the {weather.FORECAST_DAYS}-day forecast."
            return success(found, message)
        forecast = await weather.get_forecast(count)
    except weather.WeatherUnavailable:
        raise weather_unavailable() from None
    noun = "day" if len(forecast) == 1 else "days"
    return success(forecast, f"Weather for {len(forecast)} {noun} in {weather.LOCATION}.")
