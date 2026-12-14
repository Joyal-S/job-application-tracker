import re

import pytest

from app import create_app
import db


def test_public_starter_routes(client):
    """Landing, About, and Health routes respond cleanly and hide /health from nav."""
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    home_html = home_resp.get_data(as_text=True)
    assert "Take Control of Your Job Search" in home_html
    assert "How It Works" in home_html
    assert 'href="/health"' not in home_html

    assert client.get("/about").status_code == 200

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.get_json() == {"status": "ok"}


def test_register_hashes_password_and_blocks_duplicate_email(app, client):
    """Registration hashes passwords and rejects duplicate emails with 409."""
    resp = client.post(
        "/register",
        data={
            "username": "alice",
            "email": "Alice@Example.com",
            "password": "securepassword123",
            "confirm_password": "securepassword123",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")

    conn = db.create_connection(app.config["DATABASE"])
    try:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            ("alice@example.com",),
        ).fetchone()
    finally:
        conn.close()

    assert user is not None
    assert user["password_hash"] != "securepassword123"
    assert user["password_hash"].startswith(("scrypt:", "pbkdf2:"))

    dup_resp = client.post(
        "/register",
        data={
            "username": "alice2",
            "email": "alice@example.com",
            "password": "securepassword123",
            "confirm_password": "securepassword123",
        },
    )
    assert dup_resp.status_code == 409
    assert b"already exists" in dup_resp.data


def test_register_invalid_inputs_show_errors(client):
    """Invalid username, email, or short password return 400 with feedback."""
    bad_user = client.post(
        "/register",
        data={"username": "a", "email": "a@example.com", "password": "password123"},
    )
    assert bad_user.status_code == 400
    assert b"Username must be between" in bad_user.data

    bad_email = client.post(
        "/register",
        data={"username": "alice", "email": "not-an-email", "password": "password123"},
    )
    assert bad_email.status_code == 400
    assert b"valid email" in bad_email.data

    bad_pw = client.post(
        "/register",
        data={
            "username": "alice",
            "email": "a@example.com",
            "password": "short",
            "confirm_password": "short",
        },
    )
    assert bad_pw.status_code == 400
    assert b"between 8 and 128 characters" in bad_pw.data

    mismatch_pw = client.post(
        "/register",
        data={
            "username": "alice",
            "email": "a@example.com",
            "password": "password123",
            "confirm_password": "different123",
        },
    )
    assert mismatch_pw.status_code == 400
    assert b"Passwords do not match." in mismatch_pw.data


def test_login_logout_and_safe_next_redirect(client):
    """Login validates credentials, guards next URLs, and logout clears session."""
    client.post(
        "/register",
        data={
            "username": "alice",
            "email": "alice@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )

    bad_login = client.post(
        "/login",
        data={"email": "alice@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401
    assert b"Invalid email or password." in bad_login.data

    unsafe_next = client.post(
        "/login",
        data={
            "email": "alice@example.com",
            "password": "password123",
            "next": "https://evil.example.com",
        },
        follow_redirects=False,
    )
    assert unsafe_next.status_code == 302
    assert unsafe_next.headers["Location"] == "/dashboard"

    home_html = client.get("/").get_data(as_text=True)
    assert "Signed in as" in home_html
    assert "alice" in home_html

    logout_resp = client.post("/logout", follow_redirects=False)
    assert logout_resp.status_code == 302
    assert logout_resp.headers["Location"].endswith("/login")

    # Protected routes redirect back to /login after logout.
    dash_resp = client.get("/dashboard", follow_redirects=False)
    assert dash_resp.status_code == 302
    assert "/login?next=/dashboard" in dash_resp.headers["Location"]

    # Valid safe next redirect is honored.
    safe_next = client.post(
        "/login",
        data={
            "email": "alice@example.com",
            "password": "password123",
            "next": "/about",
        },
        follow_redirects=False,
    )
    assert safe_next.status_code == 302
    assert safe_next.headers["Location"] == "/about"


def test_production_secret_key_and_cookie_security(monkeypatch):
    """Production mode requires SECRET_KEY and enables secure session cookies."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()

    monkeypatch.setenv("SECRET_KEY", "dev-local-secret-change-me")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()

    monkeypatch.setenv("SECRET_KEY", "a-very-strong-random-production-secret")
    prod_app = create_app()
    assert prod_app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert prod_app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    dev_app = create_app()
    assert dev_app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert dev_app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert dev_app.config["SESSION_COOKIE_SECURE"] is False


def test_csrf_protection_blocks_post_without_token(app):
    """When CSRF protection is enabled, missing tokens return 400 and valid tokens succeed."""
    app.config["WTF_CSRF_ENABLED"] = True
    csrf_client = app.test_client()

    resp = csrf_client.post(
        "/register",
        data={
            "username": "alice",
            "email": "alice@example.com",
            "password": "password123",
        },
    )
    assert resp.status_code == 400
    assert b"security verification" in resp.data

    get_resp = csrf_client.get("/register")
    match = re.search(
        r'name="csrf_token"\s+value="([^"]+)"',
        get_resp.get_data(as_text=True),
    )
    assert match is not None

    ok_resp = csrf_client.post(
        "/register",
        data={
            "csrf_token": match.group(1),
            "username": "alice",
            "email": "alice@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert ok_resp.status_code == 302
