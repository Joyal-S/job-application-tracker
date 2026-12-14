from datetime import datetime, timedelta


def test_interview_crud_and_upcoming_past_listing(auth_client_factory):
    """Users can add, view, edit, and delete interview rounds for their apps."""
    alice, _ = auth_client_factory("alice", "alice@example.com")

    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme Corp",
            "job_title": "Python Engineer",
            "applied_date": "2026-12-01",
            "status": "Interview",
        },
    )

    past_dt = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
    future_dt = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")

    r_past = alice.post(
        "/applications/1/interviews/new",
        data={
            "round_name": "Recruiter Screen",
            "scheduled_at": past_dt,
            "mode": "Phone",
            "preparation_notes": "Review CV",
        },
        follow_redirects=False,
    )
    assert r_past.status_code == 302

    r_future = alice.post(
        "/applications/1/interviews/new",
        data={
            "round_name": "Technical Round 1",
            "scheduled_at": future_dt,
            "mode": "Video",
            "preparation_notes": "Practice SQL",
        },
        follow_redirects=False,
    )
    assert r_future.status_code == 302

    interviews_html = alice.get("/interviews").get_data(as_text=True)
    assert "Recruiter Screen" in interviews_html
    assert "Technical Round 1" in interviews_html

    edit_resp = alice.post(
        "/interviews/2/edit",
        data={
            "round_name": "System Design Round",
            "scheduled_at": future_dt,
            "mode": "Onsite",
            "preparation_notes": "Architecture review",
            "interview_questions": "Design URL shortener",
            "feedback": "Scheduled",
        },
        follow_redirects=False,
    )
    assert edit_resp.status_code == 302

    details_html = alice.get("/applications/1").get_data(as_text=True)
    assert "System Design Round" in details_html

    prep_html = alice.get("/interviews/2").get_data(as_text=True)
    assert "System Design Round" in prep_html
    assert "Architecture review" in prep_html
    assert "Design URL shortener" in prep_html
    assert "Scheduled" in prep_html

    del_resp = alice.post("/interviews/1/delete", follow_redirects=False)
    assert del_resp.status_code == 302
    details_after = alice.get("/applications/1").get_data(as_text=True)
    assert "Recruiter Screen" not in details_after
    assert "System Design Round" in details_after


def test_invalid_interview_form_returns_400(auth_client_factory):
    """Invalid interview round fields return 400 with clear messages."""
    alice, _ = auth_client_factory("alice", "alice@example.com")
    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Engineer",
            "applied_date": "2026-12-01",
            "status": "Interview",
        },
    )

    bad_round = alice.post(
        "/applications/1/interviews/new",
        data={"round_name": "", "scheduled_at": "2026-12-20T10:00"},
    )
    assert bad_round.status_code == 400
    assert b"Interview round name is required." in bad_round.data

    bad_dt = alice.post(
        "/applications/1/interviews/new",
        data={"round_name": "Tech", "scheduled_at": "2026-02-30T10:00"},
    )
    assert bad_dt.status_code == 400
    assert b"Scheduled date/time must be valid" in bad_dt.data


def test_interview_ownership_isolation_returns_404(auth_client_factory):
    """Another user receives 404 for another user's application/interview."""
    alice, _ = auth_client_factory("alice", "alice@example.com")
    bob, _ = auth_client_factory("bob", "bob@example.com")

    alice.post(
        "/applications/new",
        data={
            "company_name": "Acme",
            "job_title": "Engineer",
            "applied_date": "2026-12-01",
            "status": "Interview",
        },
    )
    future_dt = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    alice.post(
        "/applications/1/interviews/new",
        data={"round_name": "Private Round", "scheduled_at": future_dt, "mode": "Video"},
    )

    assert bob.get("/applications/1/interviews/new").status_code == 404
    assert (
        bob.post(
            "/applications/1/interviews/new",
            data={"round_name": "Hack", "scheduled_at": future_dt},
        ).status_code
        == 404
    )
    assert bob.get("/interviews/1").status_code == 404
    assert bob.get("/interviews/1/edit").status_code == 404
    assert (
        bob.post(
            "/interviews/1/edit",
            data={"round_name": "Hack", "scheduled_at": future_dt},
        ).status_code
        == 404
    )
    assert bob.post("/interviews/1/delete").status_code == 404
    assert "Private Round" not in bob.get("/interviews").get_data(as_text=True)
