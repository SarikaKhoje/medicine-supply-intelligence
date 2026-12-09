from tests.conftest import login_token


def test_login_and_me_profile(client):
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "System Administrator"
    assert data["permissions"]["cross_facility"] is True


def test_invalid_login_rejected(client):
    res = client.post("/api/auth/login", json={"email": "admin@medisync.ai", "password": "WrongPassword!"})
    assert res.status_code == 401


def test_unauthenticated_access_blocked(client):
    res = client.get("/api/reports/dashboard")
    assert res.status_code == 401


def test_facility_level_isolation_enforced(client):
    mumbai_token = login_token(client, "director.mumbai@medisync.ai", "Hospital@1234")
    headers = {"Authorization": f"Bearer {mumbai_token}"}

    # Own facility (id=1) succeeds
    own = client.get("/api/facilities/1", headers=headers)
    assert own.status_code == 200

    # Other facility (id=2 Pune) must be blocked with 403
    other_fac = client.get("/api/facilities/2", headers=headers)
    assert other_fac.status_code == 403

    other_inv = client.get("/api/inventory?facility_id=2", headers=headers)
    assert other_inv.status_code == 403

    other_stockout = client.get("/api/ai/stockout-predictions?facility_id=2", headers=headers)
    assert other_stockout.status_code == 403


def test_rbac_role_permissions(client):
    staff_token = login_token(client, "staff.nashik@medisync.ai", "Staff@1234")
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    # Staff can view stockout predictions for own facility
    ok = client.get("/api/ai/stockout-predictions", headers=staff_headers)
    assert ok.status_code == 200

    # Staff cannot retrain ML models, adjust inventory, or run simulations
    assert client.post("/api/ai/train", headers=staff_headers).status_code == 403
    assert (
        client.post(
            "/api/simulations/run",
            headers=staff_headers,
            json={"name": "Unauthorized", "demand_multiplier": 1.3},
        ).status_code
        == 403
    )

    # Inventory manager cannot approve procurement or retrain models
    inv_token = login_token(client, "inventory.nagpur@medisync.ai", "Inventory@1234")
    inv_headers = {"Authorization": f"Bearer {inv_token}"}
    assert client.post("/api/ai/train", headers=inv_headers).status_code == 403
    assert client.post("/api/procurement/1/approve", headers=inv_headers).status_code == 403


def test_security_headers_present(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
