"""App settings, read from environment variables and backend/.env."""
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# Every "day" and "month" in the app (daily resets, streaks, monthly reports) is a Baku day or month.
TIMEZONE = ZoneInfo("Asia/Baku")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # production: Secure cookies, no mock tokens, no seed data (app/main.py, app/auth.py,
    # app/routes/auth.py). Any other value (e.g. "prod") stops the app at startup, so a typo can never
    # turn a production server into a development one.
    APP_ENV: Literal["development", "test", "production"] = "development"
    MONGODB_URI: str = ""
    MONGODB_DB: str = "listmates"

    # Where the React app runs; sign-in redirects back here.
    FRONTEND_URL: str = "http://localhost:5173"

    # Google sign-in (Google Cloud -> Google Auth Platform -> Clients). Secret: never log it.
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/google/callback"

    # Signs the login cookie. Secret: never log it.
    JWT_SECRET: str = ""

    # AI (app/ai.py): an OpenAI-compatible Chat Completions API. Keys are secrets: never log them.
    AI_PROVIDER: str = "groq"  # groq | gemini (the backup)
    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    AI_MODEL: str = ""  # empty: the provider's default model (see app/ai.py)
    AI_TIMEOUT_SECONDS: float = 20

    # Gmail (app/gmail.py): every email goes out from ONE sender account. Get its refresh token with
    # python scripts/gmail_authorize.py. The token is a secret: never log it.
    GMAIL_SENDER_REFRESH_TOKEN: str = ""
    GMAIL_SENDER_EMAIL: str = ""  # the address of that account

    # Monitoring alerts (app/telegram.py, docs/monitoring.md). The bot token is a secret: never log it.
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""


settings = Settings()
