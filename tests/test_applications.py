import sqlite3

import pytest

import db


def test_application_crud_and_status_history(app, auth_client_factory):
    """Creating, editing, searching, and deleting applications updates history."""
    alice, _ = auth_client_factory("alice", "alice@example.com")

    create_resp = alice.post(
        "/applications/new",
        data={
            "company_name": "Acme Corp",
            "job_title": "Python Backend Developer",
            "location": "Remote",
            "job_type": "Full-time",
            "applied_date": "2026-12-10",
            "job_link": "https://acme.example.com/jobs/1",
            "application_source": "LinkedIn",
            "status": "Applied",
            "notes": "Submitted resume",
        },
        follow_redirects=False,
    )
    assert create_resp.status_code == 302
    assert create_resp.headers["Location"].endswith("/applications/1")

    # Edit without changing status should NOT duplicate status_history.
    edit_same = alice.post(
        "/applications/1/edit",
        data={
            "company_name": "Acme Corp",
            "job_title": "Python Backend Developer",
            "location": "Hybrid",
            "job_type": "Full-time",
            "applied_date": "2026-12-10",
            "job_link": "https://acme.example.com/jobs/1",
            "application_source": "LinkedIn",
            "status": "Applied",
            "notes": "Updated location",
        },
    )
    assert edit_same.status_code == 302

    # Edit WITH status change should append a new status_history row.
    edit_changed = alice.post(
        "/applications/1/edit",
        data={
            "company_name": "Acme Corp",
            "job_title": "Python Backend Developer",
            "location": "Hybrid",
            "job_type": "Full-time",
            "applied_date": "2026-12-10",
            "job_link": "https://acme.example.com/jobs/1",
            "application_source": "LinkedIn",
            "status": "Interview",
            "notes": "Invited to round 1",
        },
    )
    assert edit_changed.status_code == 302

    conn = db.create_connection(app.config["DATABASE"])
    try:
        rows = conn.execute(
            "SELECT status FROM status_history WHERE application_id = 1 ORDER BY history_id ASC"
        ).fetchall()
    finally:
        conn.close()
    assert [r["status"] for r in rows] == ["Applied", "Interview"]

    # Search and filter
    alice.post(
        "/applications/new",
        data={
            "company_name": "Globex",
            "job_title": "Junior Engineer",
            "applied_date": "2026-12-12",
            "status": "Under Review",
        },
    )
    search_html = alice.get("/applications?q=Acme").get_data(as_text=True)
    assert "Acme Corp" in search_html and "Globex" not in search_html

    filter_html = alice.get("/applications?status=Under+Review").get_data(as_text=True)
    assert "Globex" in filter_html and "Acme Corp" not in filter_html

    # Delete cascades to status_history
    del_resp = alice.post("/applications/1/delete", follow_redirects=False)
    assert del_resp.status_code == 302
    assert alice.get("/applications/1").status_code == 404

    conn = db.create_connection(app.config["DATABASE"])
    try:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM status_history WHERE application_id = 1"
        ).fetchone()[0]
    finally:
        conn.close()
    assert remaining == 0


def test_invalid_application_form_returns_400(auth_client_factory):
    """Invalid dates, links, and empty required fields return 400 with messages."""
    alice, _ = auth_client_factory("alice", "alice@example.com")

    bad_company = alice.post(
        "/applications/new",
        data={
            "company_name": "",
            "job_title": "Engineer",
            "applied_date": "2026-12-10",
            "status": "Applied",
        },
    )
    assert bad_company.status_code == 400
    assert b"Company name is required." in bad_company.data

    bad_date = alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Engineer",
            "applied_date": "2026-02-30",
            "status": "Applied",
        },
    )
    assert bad_date.status_code == 400
    assert b"YYYY-MM-DD" in bad_date.data

    bad_link = alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Engineer",
            "applied_date": "2026-12-10",
            "status": "Applied",
            "job_link": "javascript:alert(1)",
        },
    )
    assert bad_link.status_code == 400
    assert b"http:// or https://" in bad_link.data


def test_application_ownership_isolation_returns_404(auth_client_factory):
    """Another user receives 404 when viewing, editing, or deleting others' apps."""
    alice, _ = auth_client_factory("alice", "alice@example.com")
    bob, _ = auth_client_factory("bob", "bob@example.com")

    alice.post(
        "/applications/new",
        data={
            "company_name": "AliceSecretCo",
            "job_title": "Backend Dev",
            "applied_date": "2026-12-10",
            "status": "Applied",
        },
    )

    assert "AliceSecretCo" not in bob.get("/applications").get_data(as_text=True)
    assert bob.get("/applications/1").status_code == 404
    assert bob.get("/applications/1/edit").status_code == 404
    assert (
        bob.post(
            "/applications/1/edit",
            data={
                "company_name": "Tampered",
                "job_title": "Tampered",
                "applied_date": "2026-12-10",
                "status": "Applied",
            },
        ).status_code
        == 404
    )
    assert bob.post("/applications/1/delete").status_code == 404


def test_location_and_literal_wildcard_search(auth_client_factory):
    """Search matches location and escapes literal '%' characters properly."""
    alice, _ = auth_client_factory("alice", "alice@example.com")
    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Backend Role",
            "location": "Bengaluru",
            "applied_date": "2026-12-10",
            "status": "Applied",
        },
    )
    alice.post(
        "/applications/new",
        data={
            "company_name": "Globex",
            "job_title": "100% Remote Dev",
            "location": "Austin",
            "applied_date": "2026-12-11",
            "status": "Applied",
        },
    )

    loc_html = alice.get("/applications?q=Bengaluru").get_data(as_text=True)
    assert "Backend Role" in loc_html and "100% Remote Dev" not in loc_html

    pct_html = alice.get("/applications?q=100%25").get_data(as_text=True)
    assert "100% Remote Dev" in pct_html and "Backend Role" not in pct_html


def test_database_check_constraint_and_safe_migration(tmp_path):
    """CHECK constraints reject invalid statuses and migrate_db preserves legacy data."""
    legacy_db = tmp_path / "legacy.db"
    conn = db.create_connection(legacy_db)
    try:
        conn.executescript(
            """
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE applications (
                application_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                company_name TEXT NOT NULL,
                job_title TEXT NOT NULL,
                location TEXT,
                job_type TEXT,
                applied_date TEXT NOT NULL,
                job_link TEXT,
                application_source TEXT,
                status TEXT NOT NULL DEFAULT 'Applied',
                notes TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            );
            CREATE TABLE interviews (
                interview_id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                round_name TEXT NOT NULL,
                scheduled_at TEXT NOT NULL,
                mode TEXT,
                preparation_notes TEXT,
                interview_questions TEXT,
                feedback TEXT,
                FOREIGN KEY (application_id) REFERENCES applications (application_id) ON DELETE CASCADE
            );
            CREATE TABLE status_history (
                history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                FOREIGN KEY (application_id) REFERENCES applications (application_id) ON DELETE CASCADE
            );
            INSERT INTO users (username, email, password_hash)
            VALUES ('alice', 'alice@example.com', 'hash');
            INSERT INTO applications (user_id, company_name, job_title, applied_date, status)
            VALUES (1, 'LegacyCo', 'Engineer', '2026-12-01', 'Interview');
            INSERT INTO interviews (application_id, round_name, scheduled_at)
            VALUES (1, 'Round 1', '2026-12-20 10:00');
            INSERT INTO status_history (application_id, status, changed_at)
            VALUES (1, 'Interview', '2026-12-01');
            """
        )
        conn.commit()
    finally:
        conn.close()

    assert db.migrate_db(legacy_db) is True
    # Running migrate_db again is a no-op.
    assert db.migrate_db(legacy_db) is False

    conn = db.create_connection(legacy_db)
    try:
        app_row = conn.execute("SELECT * FROM applications WHERE application_id = 1").fetchone()
        int_row = conn.execute("SELECT * FROM interviews WHERE application_id = 1").fetchone()
        hist_row = conn.execute("SELECT * FROM status_history WHERE application_id = 1").fetchone()
        assert app_row["company_name"] == "LegacyCo"
        assert int_row["round_name"] == "Round 1"
        assert hist_row["status"] == "Interview"

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO applications (user_id, company_name, job_title, applied_date, status) VALUES (?, ?, ?, ?, ?)",
                (1, "BadCo", "Dev", "2026-12-10", "InvalidStatus"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO status_history (application_id, status, changed_at) VALUES (?, ?, ?)",
                (1, "InvalidStatus", "2026-12-10"),
            )
    finally:
        conn.close()
