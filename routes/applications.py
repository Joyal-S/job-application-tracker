from datetime import date
import re
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

import db
from db import VALID_APPLICATION_STATUSES as VALID_STATUSES
from routes.auth import login_required

applications_bp = Blueprint("applications", __name__)

JOB_TYPES = (
    "Full-time",
    "Part-time",
    "Internship",
    "Contract",
    "Freelance",
)
ISO_DATE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _escape_like(value: str) -> str:
    """Escape SQLite LIKE wildcard characters (\\, %, _) for literal substring search."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_owned_application(app_id: int):
    """Fetch an application owned by g.user, or abort with 404."""
    application = db.get_db().execute(
        """
        SELECT application_id, user_id, company_name, job_title, location,
               job_type, applied_date, job_link, application_source,
               status, notes
        FROM applications
        WHERE application_id = ? AND user_id = ?
        """,
        (app_id, g.user["user_id"]),
    ).fetchone()
    if application is None:
        abort(404)
    return application


def _is_valid_iso_date(value: str) -> bool:
    """Return True if value is a valid calendar date in YYYY-MM-DD format."""
    if not ISO_DATE_REGEX.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _is_valid_http_url(value: str) -> bool:
    """Return True if value is an http:// or https:// URL with a host."""
    parsed = urlsplit(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _parse_and_validate_form(form) -> tuple[dict[str, str], str | None]:
    """Extract and validate job application form fields."""
    data = {
        "company_name": form.get("company_name", "").strip(),
        "job_title": form.get("job_title", "").strip(),
        "location": form.get("location", "").strip(),
        "job_type": form.get("job_type", "").strip(),
        "applied_date": form.get("applied_date", "").strip(),
        "job_link": form.get("job_link", "").strip(),
        "application_source": form.get("application_source", "").strip(),
        "status": form.get("status", "").strip(),
        "notes": form.get("notes", "").strip(),
    }

    if not data["company_name"]:
        return data, "Company name is required."
    if not data["job_title"]:
        return data, "Job title is required."
    if not _is_valid_iso_date(data["applied_date"]):
        return data, "Applied date must be a valid date in YYYY-MM-DD format."
    if data["status"] not in VALID_STATUSES:
        return data, "Please select a valid application status."
    if data["job_link"] and not _is_valid_http_url(data["job_link"]):
        return data, "Job link must start with http:// or https://."

    return data, None


@applications_bp.get("/applications")
@login_required
def list_applications():
    """List the logged-in user's applications with optional search/status filter."""
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    query = """
        SELECT application_id, company_name, job_title, location,
               job_type, applied_date, job_link, application_source,
               status, notes
        FROM applications
        WHERE user_id = ?
    """
    params: list[object] = [g.user["user_id"]]

    if search:
        like_term = f"%{_escape_like(search)}%"
        query += (
            " AND ("
            "company_name LIKE ? ESCAPE '\\' "
            "OR job_title LIKE ? ESCAPE '\\' "
            "OR COALESCE(location, '') LIKE ? ESCAPE '\\'"
            ")"
        )
        params.extend([like_term, like_term, like_term])

    if status_filter in VALID_STATUSES:
        query += " AND status = ?"
        params.append(status_filter)

    query += " ORDER BY applied_date DESC, application_id DESC"

    applications = db.get_db().execute(query, params).fetchall()
    return render_template(
        "applications/index.html",
        applications=applications,
        search=search,
        status_filter=status_filter,
        statuses=VALID_STATUSES,
    )


@applications_bp.route("/applications/new", methods=["GET", "POST"])
@login_required
def create_application():
    """Create a new job application and its initial status_history entry."""
    if request.method == "POST":
        form_data, error = _parse_and_validate_form(request.form)
        if error is not None:
            flash(error, "danger")
            return (
                render_template(
                    "applications/add.html",
                    form_data=form_data,
                    statuses=VALID_STATUSES,
                    job_types=JOB_TYPES,
                ),
                400,
            )

        conn = db.get_db()
        cursor = conn.execute(
            """
            INSERT INTO applications (
                user_id, company_name, job_title, location, job_type,
                applied_date, job_link, application_source, status, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["user_id"],
                form_data["company_name"],
                form_data["job_title"],
                form_data["location"],
                form_data["job_type"],
                form_data["applied_date"],
                form_data["job_link"],
                form_data["application_source"],
                form_data["status"],
                form_data["notes"],
            ),
        )
        new_app_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO status_history (application_id, status, changed_at)
            VALUES (?, ?, ?)
            """,
            (new_app_id, form_data["status"], db.today_iso()),
        )
        conn.commit()

        flash("Job application added.", "success")
        return redirect(
            url_for("applications.application_details", app_id=new_app_id)
        )

    default_data = {"applied_date": db.today_iso(), "status": "Applied"}
    return render_template(
        "applications/add.html",
        form_data=default_data,
        statuses=VALID_STATUSES,
        job_types=JOB_TYPES,
    )


@applications_bp.get("/applications/<int:app_id>")
@login_required
def application_details(app_id: int):
    """Show a single application, its status history, and interview rounds."""
    application = get_owned_application(app_id)
    conn = db.get_db()
    history = conn.execute(
        """
        SELECT history_id, status, changed_at
        FROM status_history
        WHERE application_id = ?
        ORDER BY changed_at DESC, history_id DESC
        """,
        (app_id,),
    ).fetchall()
    interviews = conn.execute(
        """
        SELECT interview_id, application_id, round_name, scheduled_at,
               mode, preparation_notes, interview_questions, feedback
        FROM interviews
        WHERE application_id = ?
        ORDER BY scheduled_at ASC, interview_id ASC
        """,
        (app_id,),
    ).fetchall()
    return render_template(
        "applications/details.html",
        application=application,
        history=history,
        interviews=interviews,
    )


@applications_bp.route("/applications/<int:app_id>/edit", methods=["GET", "POST"])
@login_required
def edit_application(app_id: int):
    """Edit an owned application and record status changes in status_history."""
    application = get_owned_application(app_id)

    if request.method == "POST":
        form_data, error = _parse_and_validate_form(request.form)
        if error is not None:
            flash(error, "danger")
            return (
                render_template(
                    "applications/edit.html",
                    application=application,
                    form_data=form_data,
                    statuses=VALID_STATUSES,
                    job_types=JOB_TYPES,
                ),
                400,
            )

        conn = db.get_db()
        conn.execute(
            """
            UPDATE applications
            SET company_name = ?, job_title = ?, location = ?, job_type = ?,
                applied_date = ?, job_link = ?, application_source = ?,
                status = ?, notes = ?
            WHERE application_id = ? AND user_id = ?
            """,
            (
                form_data["company_name"],
                form_data["job_title"],
                form_data["location"],
                form_data["job_type"],
                form_data["applied_date"],
                form_data["job_link"],
                form_data["application_source"],
                form_data["status"],
                form_data["notes"],
                app_id,
                g.user["user_id"],
            ),
        )

        if form_data["status"] != application["status"]:
            conn.execute(
                """
                INSERT INTO status_history (application_id, status, changed_at)
                VALUES (?, ?, ?)
                """,
                (app_id, form_data["status"], db.today_iso()),
            )

        conn.commit()
        flash("Job application updated.", "success")
        return redirect(
            url_for("applications.application_details", app_id=app_id)
        )

    return render_template(
        "applications/edit.html",
        application=application,
        form_data=application,
        statuses=VALID_STATUSES,
        job_types=JOB_TYPES,
    )


@applications_bp.post("/applications/<int:app_id>/delete")
@login_required
def delete_application(app_id: int):
    """Delete an owned application (cascades to status_history and interviews)."""
    get_owned_application(app_id)
    conn = db.get_db()
    conn.execute(
        "DELETE FROM applications WHERE application_id = ? AND user_id = ?",
        (app_id, g.user["user_id"]),
    )
    conn.commit()
    flash("Job application deleted.", "info")
    return redirect(url_for("applications.list_applications"))
