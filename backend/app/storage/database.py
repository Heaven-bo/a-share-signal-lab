"""One connection per unit of work. Apply ordered, transactional SQLite migrations."""

import sqlite3
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Iterator

from app.config import settings

MIGRATIONS = Path(__file__).with_name("migrations")


_generation = object()


def revision():
    return settings.database_path, _generation


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    global _generation
    conn = sqlite3.connect(settings.database_path, timeout=20)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        if conn.total_changes:
            # Invalidate even after partial commits followed by an error.
            _generation = object()
        conn.close()


def migrate(conn: sqlite3.Connection, directory: Path = MIGRATIONS) -> None:
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
        name TEXT PRIMARY KEY,checksum TEXT NOT NULL,applied_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    applied = dict(conn.execute("SELECT name,checksum FROM schema_migrations ORDER BY name"))
    files = sorted(directory.glob("*.sql"))
    if not files or list(applied) != [p.name for p in files[: len(applied)]]:
        raise RuntimeError("数据库迁移顺序与当前版本不一致")
    for file in files:
        sql = file.read_text(encoding="utf-8")
        digest = sha256(sql.encode()).hexdigest()
        if file.name in applied:
            if digest != applied[file.name]:
                raise RuntimeError(f"已执行的迁移发生变化 {file.name}")
            continue
        # executescript implicitly commits before running the script. Keep all DDL in this transaction.
        statement = ""
        for line in sql.splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                conn.execute(statement)
                statement = ""
        if statement.strip():
            raise RuntimeError(f"迁移语句不完整 {file.name}")
        if file.name == "001_initial.sql":
            cols = {r[1] for r in conn.execute("PRAGMA table_info(market_observations)")}
            for name in ("total_cap", "circulating_cap"):
                if name not in cols:
                    conn.execute(f"ALTER TABLE market_observations ADD COLUMN {name} REAL")
        conn.execute("INSERT INTO schema_migrations(name,checksum) VALUES(?,?)", (file.name, digest))


def initialize_database() -> None:
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    with connection() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        migrate(conn)
