import os

from flask import Flask, jsonify, render_template

import db
from routes.applications import applications_bp
from routes.auth import auth_bp
from routes.interviews import interviews_bp

app = Flask(__name__)

# Load SECRET_KEY from the environment so secrets stay out of source control.
# The fallback value is strictly for local development convenience.
app.config["SECRET_KEY"] = (
    os.environ.get("SECRET_KEY") or "dev-local-secret-change-me"
)
db.init_app(app)
app.register_blueprint(auth_bp)
app.register_blueprint(applications_bp)
app.register_blueprint(interviews_bp)


@app.get("/")
def home():
    """Render the starter home page with sample dynamic data."""
    app_name = "Job Application Tracker"
    tagline = "Phase 1: Python & Flask Fundamentals"
    target_roles = [
        {"title": "Python Backend Developer", "focus": "APIs & Data Modeling"},
        {"title": "Junior Software Engineer", "focus": "Clean Code & Testing"},
        {"title": "Flask Web Developer", "focus": "Server-Rendered Templates"},
    ]
    return render_template(
        "index.html",
        app_name=app_name,
        tagline=tagline,
        target_roles=target_roles,
    )


@app.get("/about")
def about():
    """Render the About page with Phase 1 learning goals."""
    learning_goals = [
        "Structure a clean Flask project with templates and static assets",
        "Build modular HTML pages using Jinja2 template inheritance",
        "Manage dependencies with a virtual environment and commit cleanly with Git",
    ]
    return render_template("about.html", learning_goals=learning_goals)


@app.get("/health")
def health_check():
    """Return a lightweight health status response for monitoring."""
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    # Keep debug=False by default so the interactive debugger is never
    # accidentally exposed outside local development.
    app.run(debug=False)
