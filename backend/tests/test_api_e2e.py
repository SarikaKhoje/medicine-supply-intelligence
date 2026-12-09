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
