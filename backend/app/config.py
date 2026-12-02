"""App settings, read from environment variables and backend/.env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    APP_ENV: str = "development"  # development | test | production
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


settings = Settings()
