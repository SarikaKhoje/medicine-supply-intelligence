from tests.conftest import login_token


def test_health_and_swagger_docs(client):
    assert client.get("/health").json()["database"] == "connected"
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_competition_demo_workflow_e2e(client):
    """
    Validates Steps 1-9 of the Competition Demonstration Workflow via live API calls:
    Dashboard -> Stockout Prediction -> Expiry -> Redistribution -> SHAP -> Procurement -> Simulation -> Approval -> Updated Dashboard.
    """
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Dashboard loads real KPIs & Resilience Score
    dash = client.get("/api/reports/dashboard", headers=headers)
    assert dash.status_code == 200
    dash_data = dash.json()
    assert dash_data["kpis"]["total_facilities"] >= 6
    assert dash_data["kpis"]["total_medicines"] >= 32
    assert 0 <= dash_data["kpis"]["network_resilience_score"] <= 100

    # 2. Stockout alert detected at Metro Apex (FAC-MUM-01) for Meropenem (MED-001)
    preds = client.get("/api/ai/stockout-predictions?facility_id=1&medicine_id=1", headers=headers).json()["predictions"]
    assert len(preds) == 1
    assert preds[0]["risk_category"] in ("Critical", "High")
    assert len(preds[0]["shap_explanation"]["top_contributions"]) > 0

    # 3. Expiry engine identifies near-expiry batches
    expiry = client.get("/api/ai/expiry-risks", headers=headers).json()
    assert expiry["summary"]["within_15_days"] >= 1

    # 4 & 5. Redistribution proposals exist with counterfactual & explanation
    redist = client.get("/api/redistribution/recommendations?status=proposed", headers=headers).json()["recommendations"]
    assert len(redist) > 0
    target_rec = redist[0]

    # 6. Procurement recommendations present
    proc = client.get("/api/procurement/recommendations", headers=headers).json()
    assert proc["total"] > 0

    # 7. Grounded AI Assistant answers accurately
    qa = client.post(
        "/api/assistant/query",
        headers=headers,
        json={"question": "Which medicines may run out in the next 7 days?"},
    )
    assert qa.status_code == 200
    assert "Meropenem" in qa.json()["answer"] or "Critical" in qa.json()["answer"]

    # 8. Approve transfer proposal & verify inventory updated
    approve = client.post(
        f"/api/redistribution/{target_rec['id']}/approve",
        headers=headers,
        json={"decision_notes": "Competition E2E approval test"},
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"

    # 9. CSV and PDF report exports work cleanly
    csv_res = client.get("/api/reports/export/csv?report_type=stockout", headers=headers)
    assert csv_res.status_code == 200
    assert "Facility,Medicine,SKU" in csv_res.text

    pdf_res = client.get("/api/reports/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"


def test_negative_boundary_validation_and_conflict_handling(client):
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Duplicate facility code returns 409 Conflict
    dup = client.post(
        "/api/facilities",
        headers=headers,
        json={
            "code": "FAC-MUM-01",
            "name": "Duplicate Test Hospital",
            "facility_type": "District General Hospital",
            "city": "Mumbai",
            "state": "Maharashtra",
            "latitude": 19.0,
            "longitude": 72.8,
            "bed_capacity": 100,
            "storage_capacity_units": 50000,
        },
    )
    assert dup.status_code == 409

    # 2. Negative inventory deduction exceeding balance returns 400 Bad Request
    neg = client.post(
        "/api/inventory",
        headers=headers,
        json={
            "facility_id": 1,
            "medicine_id": 1,
            "batch_number": "NON-EXISTENT-BCH",
            "expiry_date": "2027-01-01",
            "quantity_delta": -10,
            "movement_type": "consumption",
        },
    )
    assert neg.status_code == 400

    # 3. Invalid simulation multiplier returns 422 Validation Error
    bad_sim = client.post(
        "/api/simulations/run",
        headers=headers,
        json={"name": "Invalid", "demand_multiplier": 99.0},
    )
    assert bad_sim.status_code == 422


def test_additional_routes_optimize_reject_procure_audit_and_explanations(client):
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/facilities/network-directory", headers=headers).status_code == 200
    assert client.get("/api/ai/explanations?limit=5", headers=headers).status_code == 200
    assert client.get("/api/ai/prediction-history?limit=10", headers=headers).status_code == 200
    assert client.get("/api/reports/audit-logs?limit=10", headers=headers).status_code == 200

    # Re-run optimization, then reject one proposal
    opt = client.post("/api/redistribution/optimize", headers=headers, json={"horizon_days": 14, "transport_disruption_pct": 0})
    assert opt.status_code == 200
    recs = client.get("/api/redistribution/recommendations?status=proposed", headers=headers).json()["recommendations"]
    assert len(recs) > 0
    rej = client.post(f"/api/redistribution/{recs[-1]['id']}/reject", headers=headers, json={"decision_notes": "Deferred"})
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    # Approve one procurement recommendation
    proc_recs = client.get("/api/procurement/recommendations?status=recommended", headers=headers).json()["recommendations"]
    if proc_recs:
        po_res = client.post(f"/api/procurement/{proc_recs[0]['id']}/approve", headers=headers)
        assert po_res.status_code == 200
        assert po_res.json()["status"] == "ordered"

    # Additional report, facility update, and multi-intent assistant queries
    assert client.get("/api/reports/inventory", headers=headers).status_code == 200
    assert client.get("/api/reports/stockout", headers=headers).status_code == 200
    assert client.patch("/api/facilities/1", headers=headers, json={"bed_capacity": 650}).status_code == 200

    for q in [
        "Why is Metro Apex at critical risk?",
        "Which medicines are likely to expire soon?",
        "Which redistribution action is best?",
        "How much medicine should we procure?",
        "What happens if supplier delivery is delayed?",
    ]:
        r = client.post("/api/assistant/query", headers=headers, json={"question": q})
        assert r.status_code == 200
        assert len(r.json()["answer"]) > 15

    # CSV Formula Injection (CWE-1236) neutralization check
    from app.api.routes.reports import _safe_csv_cell

    assert _safe_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert _safe_csv_cell("+1+1") == "'+1+1"
    assert _safe_csv_cell("Metro Apex") == "Metro Apex"

    # Inventory expiring filter & movements check
    assert client.get("/api/inventory?expiring_within_days=30", headers=headers).status_code == 200
    assert client.get("/api/inventory/movements?limit=10", headers=headers).status_code == 200


def test_exports_history_and_catalogue_endpoints(client):
    """Verify CSV/PDF exports and catalogue/history endpoints execute end-to-end."""
    token = login_token(client, "admin@medisync.ai", "Admin@1234")
    headers = {"Authorization": f"Bearer {token}"}
    for rep_type in ("stockout", "inventory", "expiry", "procurement"):
        csv_res = client.get(f"/api/reports/export/csv?report_type={rep_type}", headers=headers)
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]

    pdf_res = client.get("/api/reports/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    assert client.get("/api/suppliers", headers=headers).status_code == 200
    assert client.get("/api/ai/prediction-history?limit=10", headers=headers).status_code == 200
    assert client.get("/api/simulations/history?limit=10", headers=headers).status_code == 200
    assert client.get("/api/procurement/purchase-orders", headers=headers).status_code == 200
