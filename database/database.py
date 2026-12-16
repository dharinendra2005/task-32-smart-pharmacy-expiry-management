"""Database connection and initialization utilities for the Smart Pharmacy system."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_DB_PATH = BASE_DIR / "database" / "pharmacy_chain.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def resolve_db_path(db_path: Optional[str | Path] = None) -> Path:
    """Resolve SQLite database path from argument, environment variable, or default."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("DATABASE_PATH", "").strip()
    if env_path:
        candidate = Path(env_path)
        return candidate if candidate.is_absolute() else BASE_DIR / candidate
    return DEFAULT_DB_PATH


def get_connection(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys enabled."""
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[str | Path] = None, with_sample_data: bool = True) -> Path:
    """Initialize database tables from schema.sql and optionally seed synthetic sample data."""
    target = resolve_db_path(db_path)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(target) as conn:
        conn.executescript(schema_sql)
        if with_sample_data:
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM stores").fetchone()
            if count_row and count_row["cnt"] == 0:
                from database.sample_data import seed_sample_data

                seed_sample_data(conn)
        conn.commit()
    return target


def ensure_initialized(db_path: Optional[str | Path] = None) -> Path:
    """Ensure the database exists, schema is applied, and sample data is loaded if empty."""
    return init_db(db_path=db_path, with_sample_data=True)


def reset_and_reseed_db(db_path: Optional[str | Path] = None) -> Path:
    """Drop and recreate the SQLite database with fresh synthetic sample data."""
    target = resolve_db_path(db_path)
    if target.exists():
        target.unlink()
    return init_db(db_path=target, with_sample_data=True)


def fetch_all(
    query: str,
    params: Iterable[Any] = (),
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Execute a SELECT query and return rows as a list of dictionaries."""
    with get_connection(db_path) as conn:
        rows = conn.execute(query, tuple(params)).fetchall()
    return [dict(row) for row in rows]


def fetch_one(
    query: str,
    params: Iterable[Any] = (),
    db_path: Optional[str | Path] = None,
) -> Optional[dict[str, Any]]:
    """Execute a SELECT query and return the first row as a dictionary, or None."""
    with get_connection(db_path) as conn:
        row = conn.execute(query, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def execute_query(
    query: str,
    params: Iterable[Any] = (),
    db_path: Optional[str | Path] = None,
) -> int:
    """Execute an INSERT/UPDATE/DELETE query and return lastrowid."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(query, tuple(params))
        conn.commit()
        return int(cursor.lastrowid or 0)
