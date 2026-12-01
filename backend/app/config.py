"""App settings, read from environment variables and backend/.env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    APP_ENV: str = "development"  # development | test | production
    MONGODB_URI: str = ""
    MONGODB_DB: str = "listmates"


settings = Settings()
