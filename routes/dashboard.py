from datetime import datetime

from flask import Blueprint, g, render_template

import db
from routes.auth import login_required

dashboard_bp = Blueprint("dashboard", __name__)


def _calculate_rate(numerator: int, denominator: int) -> float:
    """Return a percentage rounded to 1 decimal place, avoiding zero division."""
    if denominator == 0:
        return 0.0
    return round((numerator / denominator) * 100, 1)


def _build_analytics_context(user_id: int) -> dict:
    """Compute real SQLite analytics and breakdowns for the given user_id."""
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = db.get_db()

    app_counts = conn.execute(
        """
        SELECT
            COUNT(*) AS total_applications,
            COALESCE(
                SUM(
                    CASE
                        WHEN status IN ('Applied', 'Under Review', 'Interview')
                        THEN 1
                        ELSE 0
                    END
                ),
                0
            ) AS pending_applications,
            COALESCE(
                SUM(CASE WHEN status = 'Offer' THEN 1 ELSE 0 END),
                0
            ) AS offers_received,
            COALESCE(
                SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END),
                0
            ) AS rejected_applications
        FROM applications
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()

    interview_counts = conn.execute(
        """
        SELECT
            COUNT(*) AS total_interviews,
            COALESCE(
                SUM(CASE WHEN i.scheduled_at >= ? THEN 1 ELSE 0 END),
                0
            ) AS upcoming_interviews
        FROM interviews AS i
        JOIN applications AS a ON i.application_id = a.application_id
        WHERE a.user_id = ?
        """,
        (now_iso, user_id),
    ).fetchone()

    total_applications = app_counts["total_applications"]

    reached_counts = conn.execute(
        """
        SELECT
            COUNT(
                DISTINCT CASE
                    WHEN h.status = 'Interview' THEN h.application_id
                END
            ) AS reached_interview,
            COUNT(
                DISTINCT CASE
                    WHEN h.status = 'Offer' THEN h.application_id
                END
            ) AS reached_offer
        FROM status_history AS h
        JOIN applications AS a ON h.application_id = a.application_id
        WHERE a.user_id = ?
        """,
        (user_id,),
    ).fetchone()

    interview_conversion_rate = _calculate_rate(
        reached_counts["reached_interview"], total_applications
    )
    offer_success_rate = _calculate_rate(
        reached_counts["reached_offer"], total_applications
    )

    monthly_rows_raw = conn.execute(
        """
        SELECT substr(applied_date, 1, 7) AS month, COUNT(*) AS count
        FROM applications
        WHERE user_id = ?
        GROUP BY month
        ORDER BY month DESC
        """,
        (user_id,),
    ).fetchall()
    max_monthly = max((r["count"] for r in monthly_rows_raw), default=0)
    monthly_rows = [
        {
            "month": row["month"],
            "count": row["count"],
            "bar_percent": _calculate_rate(row["count"], max_monthly)
            if max_monthly > 0
            else 0.0,
        }
        for row in monthly_rows_raw
    ]

    status_rows = conn.execute(
        """
        SELECT status, COUNT(*) AS count
        FROM applications
        WHERE user_id = ?
        GROUP BY status
        ORDER BY count DESC, status ASC
        """,
        (user_id,),
    ).fetchall()
    status_distribution = [
        {
            "status": row["status"],
            "count": row["count"],
            "percent": _calculate_rate(row["count"], total_applications),
        }
        for row in status_rows
    ]

    source_rows = conn.execute(
        """
        SELECT
            CASE
                WHEN application_source IS NULL OR TRIM(application_source) = ''
                    THEN 'Unspecified'
                ELSE application_source
            END AS source,
            COUNT(*) AS count
        FROM applications
        WHERE user_id = ?
        GROUP BY source
        ORDER BY count DESC, source ASC
        """,
        (user_id,),
    ).fetchall()
    source_breakdown = [
        {
            "source": row["source"],
            "count": row["count"],
            "percent": _calculate_rate(row["count"], total_applications),
        }
        for row in source_rows
    ]

    company_rows = conn.execute(
        """
        SELECT company_name, COUNT(*) AS count
        FROM applications
        WHERE user_id = ?
        GROUP BY company_name
        ORDER BY count DESC, company_name ASC
        LIMIT 10
        """,
        (user_id,),
    ).fetchall()
    company_breakdown = [
        {
            "company_name": row["company_name"],
            "count": row["count"],
            "percent": _calculate_rate(row["count"], total_applications),
        }
        for row in company_rows
    ]

    chart_data = {
        "status_labels": [item["status"] for item in status_distribution],
        "status_counts": [item["count"] for item in status_distribution],
        "monthly_labels": [row["month"] for row in reversed(monthly_rows)],
        "monthly_counts": [row["count"] for row in reversed(monthly_rows)],
    }

    summary = {
        "total_applications": total_applications,
        "pending_applications": app_counts["pending_applications"],
        "upcoming_interviews": interview_counts["upcoming_interviews"],
        "total_interviews": interview_counts["total_interviews"],
        "offers_received": app_counts["offers_received"],
        "rejected_applications": app_counts["rejected_applications"],
        "interview_conversion_rate": interview_conversion_rate,
        "offer_success_rate": offer_success_rate,
    }

    return {
        "summary": summary,
        "monthly_rows": monthly_rows,
        "status_distribution": status_distribution,
        "source_breakdown": source_breakdown,
        "company_breakdown": company_breakdown,
        "chart_data": chart_data,
    }


@dashboard_bp.get("/dashboard")
@login_required
def dashboard():
    """Render the main SaaS dashboard with overview cards, recent apps, and upcoming interviews."""
    user_id = g.user["user_id"]
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = db.get_db()

    analytics = _build_analytics_context(user_id)

    recent_applications = conn.execute(
        """
        SELECT application_id, company_name, job_title, location,
               applied_date, status
        FROM applications
        WHERE user_id = ?
        ORDER BY applied_date DESC, application_id DESC
        LIMIT 5
        """,
        (user_id,),
    ).fetchall()

    upcoming_interview_list = conn.execute(
        """
        SELECT i.interview_id, i.application_id, i.round_name, i.scheduled_at,
               i.mode, a.company_name, a.job_title
        FROM interviews AS i
        JOIN applications AS a ON i.application_id = a.application_id
        WHERE a.user_id = ? AND i.scheduled_at >= ?
        ORDER BY i.scheduled_at ASC, i.interview_id ASC
        LIMIT 5
        """,
        (user_id, now_iso),
    ).fetchall()

    return render_template(
        "dashboard/index.html",
        recent_applications=recent_applications,
        upcoming_interview_list=upcoming_interview_list,
        **analytics,
    )


@dashboard_bp.get("/analytics")
@login_required
def analytics():
    """Render the dedicated analytics breakdown page."""
    context = _build_analytics_context(g.user["user_id"])
    return render_template("dashboard/analytics.html", **context)
