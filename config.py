"""
Central configuration via pydantic-settings.
Values are read from environment variables or a .env file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Alpaca ────────────────────────────────────────────────────────────────
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True

    # ── NewsAPI ───────────────────────────────────────────────────────────────
    news_api_key: str = ""

    # ── Portfolio ─────────────────────────────────────────────────────────────
    initial_capital: float = Field(default=100_000.0, gt=0)
    max_position_pct: float = Field(default=0.10, gt=0, le=1.0)

    # ── Risk ─────────────────────────────────────────────────────────────────
    stop_loss_pct: float = Field(default=0.05, gt=0, lt=1.0)
    take_profit_pct: float = Field(default=0.15, gt=0)

    # ── Data ─────────────────────────────────────────────────────────────────
    data_cache_dir: str = "data/historical"
    log_dir: str = "logs"


settings = Settings()
