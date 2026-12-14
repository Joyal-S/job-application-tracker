from datetime import datetime
import re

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
from routes.applications import get_owned_application
from routes.auth import login_required

interviews_bp = Blueprint("interviews", __name__)

INTERVIEW_MODES = (
    "Video",
    "Phone",
    "Onsite",
    "Technical Assessment",
    "Other",
)
DATETIME_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?$")


def _get_owned_interview(interview_id: int):
    """Fetch an interview owned by g.user via its application, or abort 404."""
    interview = db.get_db().execute(
        """
        SELECT i.interview_id, i.application_id, i.round_name, i.scheduled_at,
               i.mode, i.preparation_notes, i.interview_questions, i.feedback,
               a.company_name, a.job_title
        FROM interviews AS i
        JOIN applications AS a ON i.application_id = a.application_id
        WHERE i.interview_id = ? AND a.user_id = ?
        """,
        (interview_id, g.user["user_id"]),
    ).fetchone()
    if interview is None:
        abort(404)
    return interview


def _normalize_scheduled_at(value: str) -> str | None:
    """Validate and normalize date/datetime input to 'YYYY-MM-DD HH:MM'."""
    if not DATETIME_REGEX.match(value):
        return None
    try:
        if len(value) == 10:
            parsed = datetime.strptime(value, "%Y-%m-%d")
        else:
            parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.strftime("%Y-%m-%d %H:%M")


def _parse_and_validate_interview_form(
    form,
) -> tuple[dict[str, str], str | None]:
    """Extract and validate interview round fields."""
    raw_scheduled = form.get("scheduled_at", "").strip()
    data = {
        "round_name": form.get("round_name", "").strip(),
        "scheduled_at": raw_scheduled,
        "mode": form.get("mode", "").strip(),
        "preparation_notes": form.get("preparation_notes", "").strip(),
        "interview_questions": form.get("interview_questions", "").strip(),
        "feedback": form.get("feedback", "").strip(),
    }

    if not data["round_name"]:
        return data, "Interview round name is required."

    normalized_dt = _normalize_scheduled_at(raw_scheduled)
    if normalized_dt is None:
        return (
            data,
            "Scheduled date/time must be valid (YYYY-MM-DD HH:MM or picker value).",
        )
    data["scheduled_at"] = normalized_dt

    if data["mode"] and data["mode"] not in INTERVIEW_MODES:
        return data, "Please select a valid interview mode."

    return data, None


@interviews_bp.get("/interviews")
@login_required
def list_interviews():
    """Show upcoming and past interview rounds for the logged-in user."""
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = db.get_db()

    base_select = """
        SELECT i.interview_id, i.application_id, i.round_name, i.scheduled_at,
               i.mode, i.preparation_notes, i.interview_questions, i.feedback,
               a.company_name, a.job_title
        FROM interviews AS i
        JOIN applications AS a ON i.application_id = a.application_id
        WHERE a.user_id = ?
    """

    upcoming_interviews = conn.execute(
        base_select + " AND i.scheduled_at >= ? ORDER BY i.scheduled_at ASC, i.interview_id ASC",
        (g.user["user_id"], now_iso),
    ).fetchall()

    past_interviews = conn.execute(
        base_select + " AND i.scheduled_at < ? ORDER BY i.scheduled_at DESC, i.interview_id DESC",
        (g.user["user_id"], now_iso),
    ).fetchall()

    return render_template(
        "interviews/index.html",
        upcoming_interviews=upcoming_interviews,
        past_interviews=past_interviews,
    )


@interviews_bp.get("/interviews/<int:interview_id>")
@login_required
def interview_details(interview_id: int):
    """Show interview details, preparation notes, questions, and feedback."""
    interview = _get_owned_interview(interview_id)
    return render_template(
        "interviews/details.html",
        interview=interview,
    )


@interviews_bp.route(
    "/applications/<int:app_id>/interviews/new", methods=["GET", "POST"]
)
@login_required
def create_interview(app_id: int):
    """Add an interview round to an owned job application."""
    application = get_owned_application(app_id)

    if request.method == "POST":
        form_data, error = _parse_and_validate_interview_form(request.form)
        if error is not None:
            flash(error, "danger")
            return (
                render_template(
                    "interviews/add.html",
                    application=application,
                    form_data=form_data,
                    modes=INTERVIEW_MODES,
                ),
                400,
            )

        conn = db.get_db()
        conn.execute(
            """
            INSERT INTO interviews (
                application_id, round_name, scheduled_at, mode,
                preparation_notes, interview_questions, feedback
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                app_id,
                form_data["round_name"],
                form_data["scheduled_at"],
                form_data["mode"],
                form_data["preparation_notes"],
                form_data["interview_questions"],
                form_data["feedback"],
            ),
        )
        conn.commit()
        flash("Interview round added.", "success")
        return redirect(
            url_for("applications.application_details", app_id=app_id)
        )

    default_data = {"scheduled_at": f"{db.today_iso()} 10:00"}
    return render_template(
        "interviews/add.html",
        application=application,
        form_data=default_data,
        modes=INTERVIEW_MODES,
    )


@interviews_bp.route("/interviews/<int:interview_id>/edit", methods=["GET", "POST"])
@login_required
def edit_interview(interview_id: int):
    """Edit an interview round belonging to the logged-in user."""
    interview = _get_owned_interview(interview_id)

    if request.method == "POST":
        form_data, error = _parse_and_validate_interview_form(request.form)
        if error is not None:
            flash(error, "danger")
            return (
                render_template(
                    "interviews/edit.html",
                    interview=interview,
                    form_data=form_data,
                    modes=INTERVIEW_MODES,
                ),
                400,
            )

        conn = db.get_db()
        conn.execute(
            """
            UPDATE interviews
            SET round_name = ?, scheduled_at = ?, mode = ?,
                preparation_notes = ?, interview_questions = ?, feedback = ?
            WHERE interview_id = ? AND application_id = ?
            """,
            (
                form_data["round_name"],
                form_data["scheduled_at"],
                form_data["mode"],
                form_data["preparation_notes"],
                form_data["interview_questions"],
                form_data["feedback"],
                interview_id,
                interview["application_id"],
            ),
        )
        conn.commit()
        flash("Interview round updated.", "success")
        return redirect(
            url_for(
                "applications.application_details",
                app_id=interview["application_id"],
            )
        )

    return render_template(
        "interviews/edit.html",
        interview=interview,
        form_data=interview,
        modes=INTERVIEW_MODES,
    )


@interviews_bp.post("/interviews/<int:interview_id>/delete")
@login_required
def delete_interview(interview_id: int):
    """Delete an interview round belonging to the logged-in user."""
    interview = _get_owned_interview(interview_id)
    conn = db.get_db()
    conn.execute(
        "DELETE FROM interviews WHERE interview_id = ? AND application_id = ?",
        (interview_id, interview["application_id"]),
    )
    conn.commit()
    flash("Interview round deleted.", "info")
    return redirect(
        url_for(
            "applications.application_details",
            app_id=interview["application_id"],
        )
    )
