from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    jobs_enabled: bool = os.getenv("JOBS_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    database_path: str = os.getenv("DATABASE_PATH", "./data/a_share_signal.db")
    refresh_seconds: int = max(10, min(60, int(os.getenv("MARKET_REFRESH_SECONDS", "60"))))
    keep_days: int = max(1, int(os.getenv("MINUTE_KEEP_DAYS", "10")))
    tick_dir: str = os.getenv("TICK_DIR", "./ticks")
    market_timezone: str = os.getenv("MARKET_TIMEZONE", "Asia/Shanghai")
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",")
        if origin.strip()
    )


settings = Settings()
