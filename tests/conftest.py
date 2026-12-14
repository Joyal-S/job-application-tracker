import sys
from pathlib import Path

import pytest

# Ensure job-tracker/ is importable when pytest runs from different working dirs.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app  # noqa: E402
import db  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    """Create a fresh Flask app instance backed by a temporary SQLite database."""
    test_db_path = tmp_path / "test_job_tracker.db"
    flask_app = create_app(
        {
            "DATABASE": str(test_db_path),
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "test-secret-key",
        }
    )

    with flask_app.app_context():
        db.init_db()
        fk_enabled = db.get_db().execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_enabled == 1

    return flask_app


@pytest.fixture()
def client(app):
    """Return an unauthenticated Flask test client."""
    return app.test_client()


@pytest.fixture()
def auth_client_factory(app):
    """Return a helper that registers, logs in, and returns (client, user_id)."""

    def _create_user(username: str, email: str, password: str = "password123"):
        user_client = app.test_client()
        reg_resp = user_client.post(
            "/register",
            data={
                "username": username,
                "email": email,
                "password": password,
                "confirm_password": password,
            },
        )
        assert reg_resp.status_code == 302

        login_resp = user_client.post(
            "/login",
            data={"email": email, "password": password},
        )
        assert login_resp.status_code == 302

        conn = db.create_connection(app.config["DATABASE"])
        try:
            row = conn.execute(
                "SELECT user_id FROM users WHERE email = ?",
                (email.lower(),),
            ).fetchone()
        finally:
            conn.close()

        return user_client, row["user_id"]

    return _create_user
