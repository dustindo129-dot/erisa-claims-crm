from __future__ import annotations


def test_auth_required(client):
    assert client.get("/api/queue").status_code == 401
    assert client.get("/api/dashboard").status_code == 401


def test_login_rejects_bad_password(client):
    r = client.post(
        "/api/auth/login",
        data={"username": "demo@erisarecovery.com", "password": "wrong"},
    )
    assert r.status_code == 401


def test_queue_returns_prioritized_claims(client, auth_headers):
    r = client.get("/api/queue", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) > 0
    # None of the queued claims are paid or finally denied.
    assert all(not c["is_paid"] for c in data)
    assert all(c["status"] != "Denied - Final" for c in data)


def test_dashboard_totals(client, auth_headers):
    r = client.get("/api/dashboard", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["recovered_total"] > 0
    assert "by_hospital" in data and len(data["by_hospital"]) > 0


def test_log_and_correct_activity(client, auth_headers):
    claim_id = client.get("/api/queue", headers=auth_headers).json()[0]["id"]
    created = client.post(
        f"/api/claims/{claim_id}/activities",
        headers=auth_headers,
        json={"type": "Call", "note": "Called payer, pending review."},
    )
    assert created.status_code == 201
    activity_id = created.json()["id"]

    corrected = client.put(
        f"/api/claims/{claim_id}/activities/{activity_id}",
        headers=auth_headers,
        json={"note": "Correction: called a different payer."},
    )
    assert corrected.status_code == 200
    assert corrected.json()["corrected_from_id"] == activity_id

    detail = client.get(f"/api/claims/{claim_id}", headers=auth_headers).json()
    original = next(a for a in detail["activities"] if a["id"] == activity_id)
    assert original["is_superseded"] is True


def test_reopen_requires_reason(client, auth_headers):
    claim_id = client.get("/api/queue", headers=auth_headers).json()[0]["id"]
    # Finalizing requires a reason.
    r = client.post(
        f"/api/claims/{claim_id}/status",
        headers=auth_headers,
        json={"to_status": "Denied - Final"},
    )
    assert r.status_code == 422

    r = client.post(
        f"/api/claims/{claim_id}/status",
        headers=auth_headers,
        json={"to_status": "Denied - Final", "reason": "Upheld on final review."},
    )
    assert r.status_code == 200

    # Reopening also requires a reason.
    r = client.post(
        f"/api/claims/{claim_id}/status",
        headers=auth_headers,
        json={"to_status": "Appealed"},
    )
    assert r.status_code == 422
