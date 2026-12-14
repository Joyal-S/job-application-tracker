"""Standalone safe migration script for existing job_tracker.db files.

Usage:
    python migrate_db.py
"""

import db


def main() -> None:
    """Run idempotent schema migration against the default database path."""
    changed = db.migrate_db(db.DEFAULT_DB_PATH)
    if changed:
        print(f"Successfully migrated {db.DEFAULT_DB_PATH}")
    else:
        print(f"No migration needed for {db.DEFAULT_DB_PATH}")


if __name__ == "__main__":
    main()
