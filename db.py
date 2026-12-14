from datetime import date
from pathlib import Path
import sqlite3

import click
from flask import Flask, current_app, g

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_DB_PATH = BASE_DIR / "instance" / "job_tracker.db"

VALID_APPLICATION_STATUSES = (
    "Applied",
    "Under Review",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
)
STATUS_BADGE_CLASSES = {
    "Applied": "badge-status-applied",
    "Under Review": "badge-status-under-review",
    "Interview": "badge-status-interview",
    "Offer": "badge-status-offer",
    "Rejected": "badge-status-rejected",
    "Withdrawn": "badge-status-withdrawn",
}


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


def _table_has_status_check(conn: sqlite3.Connection, table_name: str) -> bool:
    """Return True if the table's DDL includes a CHECK constraint."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    if row is None or row["sql"] is None:
        return False
    return "CHECK" in row["sql"].upper()


def _validate_existing_statuses(conn: sqlite3.Connection) -> None:
    """Raise ValueError if existing rows contain statuses outside VALID_APPLICATION_STATUSES."""
    placeholders = ", ".join("?" for _ in VALID_APPLICATION_STATUSES)
    for table in ("applications", "status_history"):
        bad_rows = conn.execute(
            f"SELECT DISTINCT status FROM {table} WHERE status NOT IN ({placeholders})",
            VALID_APPLICATION_STATUSES,
        ).fetchall()
        if bad_rows:
            invalid = [r["status"] for r in bad_rows]
            raise ValueError(
                f"Cannot migrate {table}: found invalid status values {invalid}"
            )


def migrate_db(db_path: str | Path | None = None) -> bool:
    """Safely add status CHECK constraints to an existing SQLite DB without data loss.

    Returns True if migration was applied, or False if already up to date.
    """
    owns_conn = db_path is not None
    conn = create_connection(db_path) if owns_conn else get_db()

    try:
        has_apps = (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'applications'"
            ).fetchone()
            is not None
        )
        if not has_apps:
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
            conn.commit()
            return False

        if _table_has_status_check(conn, "applications") and _table_has_status_check(
            conn, "status_history"
        ):
            return False

        _validate_existing_statuses(conn)

        status_list_sql = ", ".join(f"'{s}'" for s in VALID_APPLICATION_STATUSES)
        # SQLite requires foreign_keys OFF while replacing parent tables in a transaction.
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("BEGIN;")
        try:
            conn.execute(
                f"""
                CREATE TABLE applications_new (
                    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    company_name TEXT NOT NULL,
                    job_title TEXT NOT NULL,
                    location TEXT,
                    job_type TEXT,
                    applied_date TEXT NOT NULL,
                    job_link TEXT,
                    application_source TEXT,
                    status TEXT NOT NULL DEFAULT 'Applied'
                        CHECK (status IN ({status_list_sql})),
                    notes TEXT,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO applications_new (
                    application_id, user_id, company_name, job_title, location,
                    job_type, applied_date, job_link, application_source,
                    status, notes
                )
                SELECT
                    application_id, user_id, company_name, job_title, location,
                    job_type, applied_date, job_link, application_source,
                    status, notes
                FROM applications
                """
            )

            conn.execute(
                f"""
                CREATE TABLE status_history_new (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    application_id INTEGER NOT NULL,
                    status TEXT NOT NULL
                        CHECK (status IN ({status_list_sql})),
                    changed_at TEXT NOT NULL,
                    FOREIGN KEY (application_id) REFERENCES applications (application_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                INSERT INTO status_history_new (
                    history_id, application_id, status, changed_at
                )
                SELECT history_id, application_id, status, changed_at
                FROM status_history
                """
            )

            conn.execute("DROP TABLE status_history")
            conn.execute("DROP TABLE applications")
            conn.execute("ALTER TABLE applications_new RENAME TO applications")
            conn.execute("ALTER TABLE status_history_new RENAME TO status_history")

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_applications_user_id ON applications (user_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_status_history_application_id ON status_history (application_id)"
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON;")

        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_violations:
            raise RuntimeError("Foreign key integrity check failed after migration.")
        return True
    finally:
        if owns_conn:
            conn.close()


def today_iso() -> str:
    """Return today's date in ISO-8601 format (YYYY-MM-DD)."""
    return date.today().isoformat()


@click.command("init-db")
def init_db_command() -> None:
    """CLI command to create the SQLite tables from schema.sql."""
    init_db()
    click.echo(f"Initialized database at {current_app.config['DATABASE']}")


@click.command("migrate-db")
def migrate_db_command() -> None:
    """CLI command to safely migrate an existing SQLite database."""
    changed = migrate_db()
    if changed:
        click.echo(f"Migrated database at {current_app.config['DATABASE']}")
    else:
        click.echo("Database schema is already up to date.")


def init_app(app: Flask) -> None:
    """Register database configuration, teardown cleanup, and CLI commands."""
    app.config.setdefault("DATABASE", str(DEFAULT_DB_PATH))
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(migrate_db_command)
