"""Database connection and a deliberately small migration runner.

Migrations are numbered SQL files in db/migrations. Each one runs once, in order, inside its
own transaction, and is recorded in `schema_migrations`. Never edit an applied migration:
add a new one.

Run with:  uv run python -m flora_pipeline.db   (or `make migrate`)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

REPO_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = REPO_ROOT / "db" / "migrations"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (run through `make`, which loads .env)")
    return url


def insert(conn: psycopg.Connection, table: str, row: dict[str, Any]) -> None:
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(map(sql.Placeholder, row)),
        ),
        row,
    )


def upsert(conn: psycopg.Connection, table: str, key: str, row: dict[str, Any]) -> int:
    """Insert a row, or update the one with the same key. Returns its id, which stays stable."""
    query = sql.SQL(
        "INSERT INTO {table} ({cols}) VALUES ({vals}) "
        "ON CONFLICT ({key}) DO UPDATE SET {sets} RETURNING id"
    ).format(
        table=sql.Identifier(table),
        cols=sql.SQL(", ").join(map(sql.Identifier, row)),
        vals=sql.SQL(", ").join(map(sql.Placeholder, row)),
        key=sql.Identifier(key),
        sets=sql.SQL(", ").join(
            sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in row
        ),
    )
    return conn.execute(query, row).fetchone()[0]


def migrate(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations and return their filenames."""
    with conn.transaction():
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "  filename text PRIMARY KEY,"
            "  applied_at timestamptz NOT NULL DEFAULT now())"
        )
    done = {name for (name,) in conn.execute("SELECT filename FROM schema_migrations")}
    applied = []
    for path in sorted(directory.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():  # all of the file, or none of it
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (path.name,))
        applied.append(path.name)
    return applied


def main() -> None:
    with psycopg.connect(database_url(), autocommit=True) as conn:
        applied = migrate(conn)
    print("Applied: " + ", ".join(applied) if applied else "Database is up to date.")


if __name__ == "__main__":
    main()
