from datetime import date
from pathlib import Path
import sqlite3

import click
from flask import Flask, current_app, g

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_DB_PATH = BASE_DIR / "instance" / "job_tracker.db"


def create_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row mapping and foreign keys enabled."""
    db_target = str(db_path)
    if db_target != ":memory:":
        Path(db_target).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_target)
    conn.row_factory = sqlite3.Row
    # SQLite disables foreign key enforcement per connection by default.
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the request-scoped SQLite connection stored on flask.g."""
    if "db" not in g:
        db_path = current_app.config.get("DATABASE", DEFAULT_DB_PATH)
        g.db = create_connection(db_path)
    return g.db


def close_db(exception: BaseException | None = None) -> None:
    """Close the request-scoped SQLite connection if one was opened."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Apply schema.sql to initialize database tables and indexes."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    if db_path is not None:
        conn = create_connection(db_path)
        try:
            conn.executescript(schema_sql)
            conn.commit()
        finally:
            conn.close()
        return

    conn = get_db()
    conn.executescript(schema_sql)
    conn.commit()


def today_iso() -> str:
    """Return today's date in ISO-8601 format (YYYY-MM-DD)."""
    return date.today().isoformat()


@click.command("init-db")
def init_db_command() -> None:
    """CLI command to create the SQLite tables from schema.sql."""
    init_db()
    click.echo(f"Initialized database at {current_app.config['DATABASE']}")


def init_app(app: Flask) -> None:
    """Register database configuration, teardown cleanup, and CLI commands."""
    app.config.setdefault("DATABASE", str(DEFAULT_DB_PATH))
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
