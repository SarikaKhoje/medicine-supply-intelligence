import pytest

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from tests.conftest import login_token


def test_login_and_me_profile(client):
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "System Administrator"
    assert data["permissions"]["cross_facility"] is True


def test_logout_revokes_jwt_server_side_and_cookie(client):
    res_login = client.post("/api/auth/login", json={"email": "admin@medisync.ai", "password": "Admin@1234"})
    assert res_login.status_code == 200
    token = res_login.json()["access_token"]
    assert "medisync_access_token" in res_login.cookies

    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200

    # Clearing in-memory revocation cache proves DB-backed RevokedToken persistence works
    from app.core.security import token_revocation_store

    token_revocation_store.reset()
    revoked_res = client.get("/api/auth/me", headers=headers)
    assert revoked_res.status_code == 401


def test_production_secret_validation_blocks_default_key():
    prod_bad = Settings(ENVIRONMENT="production")
    with pytest.raises(RuntimeError):
        prod_bad.validate_production_secrets()

    prod_good = Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="a-strong-random-production-secret-key-at-least-48-chars-long",
    )
    prod_good.validate_production_secrets()


def test_rate_limiter_enforces_429_and_retry_after(client):
    rate_limiter.reset()
    for _ in range(20):
        rate_limiter.check("auth:test-ip", limit=20, window_seconds=60)
    with pytest.raises(Exception) as exc_info:
        rate_limiter.check("auth:test-ip", limit=20, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers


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

    # Non-admin /api/facilities only lists assigned facility
    fac_list = client.get("/api/facilities", headers=headers).json()["facilities"]
    assert len(fac_list) == 1
    assert fac_list[0]["id"] == 1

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
    assert res.headers.get("X-Permitted-Cross-Domain-Policies") == "none"
    assert "default-src 'self'" in res.headers.get("Content-Security-Policy", "")


def test_cookie_only_authentication_works(client):
    login_res = client.post("/api/auth/login", json={"email": "director.mumbai@medisync.ai", "password": "Hospital@1234"})
    assert login_res.status_code == 200
    cookie_val = login_res.cookies.get("medisync_access_token")
    assert cookie_val
    # Authenticate using HttpOnly cookie only (no Authorization Bearer header)
    me_res = client.get("/api/auth/me", headers={"Cookie": f"medisync_access_token={cookie_val}"})
    assert me_res.status_code == 200
    assert me_res.json()["facility_id"] == 1


def test_public_registration_and_admin_user_management(client):
    import uuid

    opts = client.get("/api/auth/registration-options")
    assert opts.status_code == 200
    assert len(opts.json()["facilities"]) >= 6

    unique_email = f"staff.{uuid.uuid4().hex[:8]}@medisync.ai"
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Dr. Test Clinician",
            "email": unique_email,
            "password": "StrongPass99",
            "facility_id": 1,
        },
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    # Must assign least-privilege Authorized Staff role regardless of request
    assert reg_data["user"]["role"] == "Authorized Staff"
    assert reg_data["user"]["facility_id"] == 1

    # Duplicate email rejected
    dup_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Duplicate",
            "email": unique_email,
            "password": "StrongPass99",
            "facility_id": 1,
        },
    )
    assert dup_reg.status_code == 409

    # New user cannot access /api/users (403)
    staff_headers = {"Authorization": f"Bearer {reg_data['access_token']}"}
    assert client.get("/api/users", headers=staff_headers).status_code == 403

    # System Admin can list, create, and deactivate users
    admin_token = login_token(client, "admin@medisync.ai", "Admin@1234")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    u_list = client.get("/api/users", headers=admin_headers)
    assert u_list.status_code == 200
    assert any(u["email"] == unique_email for u in u_list.json()["users"])

    created_email = f"mgr.{uuid.uuid4().hex[:8]}@medisync.ai"
    u_create = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "full_name": "Inventory Lead",
            "email": created_email,
            "password": "StrongPass99",
            "role_name": "Inventory Manager",
            "facility_id": 2,
        },
    )
    assert u_create.status_code == 201
    uid = u_create.json()["id"]
    u_patch = client.patch(f"/api/users/{uid}", headers=admin_headers, json={"is_active": False})
    assert u_patch.status_code == 200
    assert u_patch.json()["is_active"] is False
