from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings


def initialize_database() -> None:
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    with connection() as conn:
        conn.executescript(
            """
            PRAGMA journal_mode = WAL;
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS market_observations (
                trade_date TEXT NOT NULL,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                exchange TEXT NOT NULL,
                industry TEXT,
                price REAL,
                pct_change REAL,
                change_amount REAL,
                open_price REAL,
                high_price REAL,
                low_price REAL,
                previous_close REAL,
                volume REAL,
                amount REAL,
                turnover_rate REAL,
                amplitude REAL,
                total_cap REAL,
                circulating_cap REAL,
                captured_at TEXT NOT NULL,
                PRIMARY KEY (trade_date, code)
            );

            CREATE TABLE IF NOT EXISTS daily_signals (
                trade_date TEXT NOT NULL,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                industry TEXT,
                is_gt5 INTEGER NOT NULL,
                is_limit_up INTEGER NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                latest_price REAL,
                latest_pct_change REAL,
                highest_pct_change REAL,
                latest_amount REAL,
                PRIMARY KEY (trade_date, code)
            );

            CREATE TABLE IF NOT EXISTS refresh_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                status TEXT NOT NULL,
                stock_count INTEGER DEFAULT 0,
                signal_count INTEGER DEFAULT 0,
                source TEXT NOT NULL,
                message TEXT
            );

            CREATE TABLE IF NOT EXISTS minutes (
                day TEXT NOT NULL, m INTEGER NOT NULL, code TEXT NOT NULL,
                sec INTEGER NOT NULL, pct REAL NOT NULL, amount REAL NOT NULL,
                net REAL, source TEXT NOT NULL, PRIMARY KEY(day,m,code)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS idx_observations_code_date
                ON market_observations(code,trade_date);
            CREATE INDEX IF NOT EXISTS idx_observations_date
                ON market_observations(trade_date);
            CREATE INDEX IF NOT EXISTS idx_signals_date
                ON daily_signals(trade_date);
            CREATE INDEX IF NOT EXISTS idx_signals_code
                ON daily_signals(code);
            """
        )
        _migrate_database(conn)
        from .research import SCHEMA
        conn.executescript(SCHEMA)
        from .desk import SCHEMA as desk_schema
        conn.executescript(desk_schema)
        from .model_lab import SCHEMA as lab_schema
        conn.executescript(lab_schema)


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """为已有表安全地添加列（若不存在）。"""
    columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _migrate_database(conn: sqlite3.Connection) -> None:
    """数据库迁移：补全新增字段。"""
    _add_column_if_missing(conn, "market_observations", "total_cap", "REAL")
    _add_column_if_missing(conn, "market_observations", "circulating_cap", "REAL")


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(settings.database_path, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
