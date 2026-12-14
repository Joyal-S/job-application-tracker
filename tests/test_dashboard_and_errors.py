from datetime import datetime, timedelta


def test_dashboard_empty_state_has_zero_rates(auth_client_factory):
    """Empty dashboard and analytics pages render empty states and 0.0% rates."""
    alice, _ = auth_client_factory("alice", "alice@example.com")

    resp = alice.get("/dashboard")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "You haven't added any applications yet." in html
    assert "No upcoming interviews." in html
    assert 'href="/health"' not in html

    analytics_resp = alice.get("/analytics")
    assert analytics_resp.status_code == 200
    analytics_html = analytics_resp.get_data(as_text=True)
    assert "No applications tracked yet" in analytics_html
    assert "0.0%" in analytics_html


def test_dashboard_metrics_and_user_isolation(auth_client_factory):
    """Dashboard calculates conversion rates from status_history and scopes by user."""
    alice, _ = auth_client_factory("alice", "alice@example.com")
    bob, _ = auth_client_factory("bob", "bob@example.com")

    # Alice: 4 applications
    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Dev 1",
            "applied_date": "2026-11-10",
            "status": "Applied",
            "application_source": "LinkedIn",
        },
    )
    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Dev 2",
            "applied_date": "2026-11-15",
            "status": "Applied",
            "application_source": "LinkedIn",
        },
    )
    alice.post(
        "/applications/new",
        data={
            "company_name": "Globex",
            "job_title": "Dev 3",
            "applied_date": "2026-12-01",
            "status": "Under Review",
            "application_source": "",
        },
    )
    alice.post(
        "/applications/new",
        data={
            "company_name": "Initech",
            "job_title": "Dev 4",
            "applied_date": "2026-12-05",
            "status": "Applied",
            "application_source": "Referral",
        },
    )

    # App 1: Applied -> Interview -> Offer
    alice.post(
        "/applications/1/edit",
        data={
            "company_name": "Acme",
            "job_title": "Dev 1",
            "applied_date": "2026-11-10",
            "status": "Interview",
            "application_source": "LinkedIn",
        },
    )
    alice.post(
        "/applications/1/edit",
        data={
            "company_name": "Acme",
            "job_title": "Dev 1",
            "applied_date": "2026-11-10",
            "status": "Offer",
            "application_source": "LinkedIn",
        },
    )

    # App 2: Applied -> Interview -> Rejected
    alice.post(
        "/applications/2/edit",
        data={
            "company_name": "Acme",
            "job_title": "Dev 2",
            "applied_date": "2026-11-15",
            "status": "Interview",
            "application_source": "LinkedIn",
        },
    )
    alice.post(
        "/applications/2/edit",
        data={
            "company_name": "Acme",
            "job_title": "Dev 2",
            "applied_date": "2026-11-15",
            "status": "Rejected",
            "application_source": "LinkedIn",
        },
    )

    # Upcoming and past interviews for Alice
    past_dt = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    future_dt = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    alice.post(
        "/applications/1/interviews/new",
        data={"round_name": "Screen", "scheduled_at": past_dt},
    )
    alice.post(
        "/applications/2/interviews/new",
        data={"round_name": "Tech", "scheduled_at": future_dt},
    )

    # Bob's private data must not affect Alice's dashboard
    bob.post(
        "/applications/new",
        data={
            "company_name": "BobPrivateCo",
            "job_title": "Secret Role",
            "applied_date": "2026-12-11",
            "status": "Offer",
            "application_source": "Direct",
        },
    )

    dash_html = alice.get("/dashboard").get_data(as_text=True)
    assert "Recent Applications" in dash_html
    assert "Upcoming Interviews" in dash_html
    assert "Acme" in dash_html
    assert "BobPrivateCo" not in dash_html

    analytics_html = alice.get("/analytics").get_data(as_text=True)
    # 2 of 4 apps reached Interview (50.0%), 1 of 4 reached Offer (25.0%)
    assert "50.0%" in analytics_html
    assert "25.0%" in analytics_html
    assert "2026-12" in analytics_html and "2026-11" in analytics_html
    assert "LinkedIn" in analytics_html and "Unspecified" in analytics_html and "Referral" in analytics_html
    assert "BobPrivateCo" not in analytics_html
    assert 'id="analytics-chart-data"' in analytics_html
    assert "statusDoughnutChart" in analytics_html
    assert "monthlyBarChart" in analytics_html


def test_custom_404_error_page(client):
    """Unknown routes render the custom 404 template extending base.html."""
    resp = client.get("/nonexistent-page")
    assert resp.status_code == 404
    assert b"Page or Record Not Found" in resp.data
    assert b"JobTracker" in resp.data


def test_custom_400_error_handler(app, client):
    """Aborted 400 requests render the custom 400 error template."""
    from flask import abort

    @app.get("/_trigger_400")
    def _trigger_400():
        abort(400)

    resp = client.get("/_trigger_400")
    assert resp.status_code == 400
    assert b"Bad Request" in resp.data
    assert b"JobTracker" in resp.data
