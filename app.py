import os

from flask import Flask, jsonify, render_template
from flask_wtf.csrf import CSRFError, CSRFProtect

import db
from routes.applications import applications_bp
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.interviews import interviews_bp

csrf = CSRFProtect()
DEV_ONLY_FALLBACK_KEY = "dev-only-insecure-secret-key"


def _resolve_app_env(test_config: dict | None) -> str:
    """Return normalized environment mode ('development', 'testing', or 'production')."""
    if test_config and test_config.get("TESTING"):
        return "testing"
    raw_env = os.environ.get("APP_ENV") or os.environ.get("FLASK_ENV") or "development"
    return raw_env.strip().lower()


def _resolve_secret_key(app_env: str, test_config: dict | None) -> str:
    """Load SECRET_KEY from environment; require an explicit key outside dev/test."""
    if test_config and test_config.get("SECRET_KEY"):
        return str(test_config["SECRET_KEY"])

    env_secret = os.environ.get("SECRET_KEY", "").strip()
    if app_env in ("development", "testing"):
        return env_secret or DEV_ONLY_FALLBACK_KEY

    if not env_secret or env_secret in (
        DEV_ONLY_FALLBACK_KEY,
        "dev-local-secret-change-me",
    ):
        raise RuntimeError(
            "SECRET_KEY environment variable must be set to a strong secret in production."
        )
    return env_secret


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    flask_app = Flask(__name__)
    app_env = _resolve_app_env(test_config)
    is_production = app_env not in ("development", "testing")
    https_enabled = (
        os.environ.get(
            "HTTPS_ENABLED", "true" if is_production else "false"
        )
        .strip()
        .lower()
        in ("1", "true", "yes")
    )

    flask_app.config.from_mapping(
        APP_ENV=app_env,
        SECRET_KEY=_resolve_secret_key(app_env, test_config),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(is_production and https_enabled),
        PREFERRED_URL_SCHEME="https"
        if (is_production and https_enabled)
        else "http",
    )

    if test_config is not None:
        flask_app.config.update(test_config)

    csrf.init_app(flask_app)
    db.init_app(flask_app)

    flask_app.register_blueprint(auth_bp)
    flask_app.register_blueprint(applications_bp)
    flask_app.register_blueprint(interviews_bp)
    flask_app.register_blueprint(dashboard_bp)

    flask_app.jinja_env.globals["status_badge_classes"] = (
        db.STATUS_BADGE_CLASSES
    )

    @flask_app.get("/")
    def home():
        """Render the public SaaS landing page for the Job Application Tracker."""
        features = [
            {
                "icon": "bi-kanban",
                "title": "Application Tracking",
                "detail": "Centralize every role, company, source, and job link in a clean, searchable pipeline.",
            },
            {
                "icon": "bi-calendar2-check",
                "title": "Interview Management",
                "detail": "Schedule multiple rounds per application and keep upcoming interviews front and center.",
            },
            {
                "icon": "bi-graph-up-arrow",
                "title": "Application Analytics",
                "detail": "Measure interview conversion rates, offer outcomes, and monthly momentum automatically.",
            },
            {
                "icon": "bi-journal-text",
                "title": "Interview Preparation",
                "detail": "Capture prep topics, expected interview questions, and post-round feedback in one place.",
            },
            {
                "icon": "bi-clock-history",
                "title": "Status Tracking",
                "detail": "Monitor every transition from Applied to Offer with an automatic chronological history timeline.",
            },
            {
                "icon": "bi-funnel",
                "title": "Job Search Organization",
                "detail": "Filter instantly by status or search across companies, titles, and locations.",
            },
        ]
        steps = [
            {
                "step": "01",
                "title": "Add your job applications",
                "detail": "Log the company, role, source, and job URL in seconds as you apply.",
            },
            {
                "step": "02",
                "title": "Track application progress",
                "detail": "Update statuses as you move forward and preserve an automatic status history.",
            },
            {
                "step": "03",
                "title": "Prepare for interviews & monitor results",
                "detail": "Organize interview rounds, prep notes, and review real conversion analytics.",
            },
        ]
        return render_template(
            "landing.html",
            features=features,
            steps=steps,
        )

    @flask_app.get("/about")
    def about():
        """Render the About page describing the V1 architecture and goals."""
        learning_goals = [
            "Clean Flask Blueprint architecture with Jinja2 template inheritance",
            "Parameterized SQLite queries with relational foreign keys and CHECK constraints",
            "Session-based authentication, password hashing, and CSRF protection",
        ]
        return render_template("about.html", learning_goals=learning_goals)

    @flask_app.get("/health")
    def health_check():
        """Return a lightweight health status response for monitoring."""
        return jsonify({"status": "ok"}), 200

    @flask_app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        """Render a clean 400 error page when CSRF validation fails."""
        return (
            render_template(
                "errors/400.html",
                error_message="Your form session expired or failed security verification. Please go back, refresh, and try again.",
            ),
            400,
        )

    @flask_app.errorhandler(400)
    def bad_request(error):
        """Render a custom 400 Bad Request page."""
        return render_template("errors/400.html", error_message=None), 400

    @flask_app.errorhandler(404)
    def page_not_found(error):
        """Render a custom 404 Not Found page."""
        return render_template("errors/404.html"), 404

    @flask_app.errorhandler(500)
    def internal_server_error(error):
        """Render a custom 500 error page without exposing internal tracebacks."""
        return render_template("errors/500.html"), 500

    return flask_app


app = create_app()


if __name__ == "__main__":
    # Keep debug=False by default so the interactive debugger is never
    # accidentally exposed outside local development.
    app.run(debug=False)
