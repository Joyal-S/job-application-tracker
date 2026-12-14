from functools import wraps
import re
import sqlite3
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import db

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_USERNAME_LENGTH = 2
MAX_USERNAME_LENGTH = 50
MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def _get_safe_next_url(next_url: str | None) -> str:
    """Return next_url only if it is a safe relative path inside this app."""
    if next_url:
        parsed = urlsplit(next_url)
        if (
            not parsed.scheme
            and not parsed.netloc
            and next_url.startswith("/")
            and not next_url.startswith("//")
            and "\\" not in next_url
        ):
            return next_url
    return url_for("dashboard.dashboard")


@auth_bp.before_app_request
def load_logged_in_user() -> None:
    """Load the authenticated user from the session onto flask.g."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    user = db.get_db().execute(
        "SELECT user_id, username, email FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()

    if user is None:
        session.clear()
        g.user = None
    else:
        g.user = user


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            flash("Please log in to access this page.", "warning")
            next_target = (
                request.full_path[:-1]
                if request.full_path.endswith("?")
                else request.full_path
            )
            return redirect(url_for("auth.login", next=next_target))
        return view(*args, **kwargs)

    return wrapped_view


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Register a new user account with a hashed password."""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password")

        error = None
        if len(username) < MIN_USERNAME_LENGTH or len(username) > MAX_USERNAME_LENGTH:
            error = f"Username must be between {MIN_USERNAME_LENGTH} and {MAX_USERNAME_LENGTH} characters."
        elif len(email) > MAX_EMAIL_LENGTH or not EMAIL_REGEX.match(email):
            error = "Please enter a valid email address."
        elif len(password) < MIN_PASSWORD_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
            error = f"Password must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH} characters."
        elif confirm_password is not None and confirm_password != password:
            error = "Passwords do not match."

        if error is not None:
            flash(error, "danger")
            return (
                render_template(
                    "register.html", username=username, email=email
                ),
                400,
            )

        password_hash = generate_password_hash(password)
        conn = db.get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, password_hash),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            flash("An account with that email already exists.", "danger")
            return (
                render_template(
                    "register.html", username=username, email=email
                ),
                409,
            )

        flash("Account created! Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an existing user and store session identity."""
    next_url = request.form.get("next") or request.args.get("next") or ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.", "danger")
            return (
                render_template(
                    "login.html", email=email, next_url=next_url
                ),
                400,
            )

        user = db.get_db().execute(
            "SELECT user_id, username, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if user is None or not check_password_hash(
            user["password_hash"], password
        ):
            flash("Invalid email or password.", "danger")
            return (
                render_template(
                    "login.html", email=email, next_url=next_url
                ),
                401,
            )

        # Clear any pre-existing session keys before assigning identity.
        session.clear()
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]

        flash(f"Welcome back, {user['username']}!", "success")
        return redirect(_get_safe_next_url(next_url))

    return render_template("login.html", next_url=next_url)


@auth_bp.post("/logout")
def logout():
    """Clear the user session and redirect to the login page."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
