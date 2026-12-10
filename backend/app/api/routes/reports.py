import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
import numpy as np
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, resolve_facility_scope
from app.db.session import get_db
from app.ml.cache import get_cached_dashboard, set_cached_dashboard
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.resilience_score import compute_network_resilience_score
from app.models.domain import (
    AuditLog,
    Facility,
    Inventory,
    Medicine,
    MedicineBatch,
    ProcurementRecommendation,
    RedistributionRecommendation,
    Supplier,
    User,
)

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


def _safe_csv_cell(value: object) -> object:
    """Neutralize CSV formula injection (CWE-1236) on untrusted string fields."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _write_safe_row(writer: csv.writer, row: list) -> None:
    writer.writerow([_safe_csv_cell(cell) for cell in row])


@router.get("/dashboard")
def get_dashboard_report(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate KPIs, resilience score, risk charts, expiry alerts, and transfer proposals."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    cached = get_cached_dashboard(scoped_facility_id)
    if cached is not None:
        return cached

    fac_q = db.query(Facility).filter(Facility.is_active == True)
    if scoped_facility_id is not None:
        fac_q = fac_q.filter(Facility.id == scoped_facility_id)
    total_facilities = fac_q.count()
    total_medicines = db.query(Medicine).count()

    inv_q = db.query(func.coalesce(func.sum(Inventory.quantity_on_hand), 0))
    if scoped_facility_id is not None:
        inv_q = inv_q.filter(Inventory.facility_id == scoped_facility_id)
    total_stock = int(inv_q.scalar() or 0)

    live = compute_live_predictions(db, facility_id=scoped_facility_id)
    preds = live["stockout_predictions"]
    critical_alerts = sum(1 for p in preds if p["risk_category"] == "Critical")
    high_risk_count = sum(1 for p in preds if p["risk_category"] == "High")

    expiry = analyze_expiry_risks(db, facility_id=scoped_facility_id)
    near_expiry_batches = (
        expiry["summary"]["within_7_days"]
        + expiry["summary"]["within_15_days"]
        + expiry["summary"]["within_30_days"]
    )

    redist_q = db.query(RedistributionRecommendation).filter(RedistributionRecommendation.status == "proposed")
    if scoped_facility_id is not None:
        redist_q = redist_q.filter(
            (RedistributionRecommendation.source_facility_id == scoped_facility_id)
            | (RedistributionRecommendation.destination_facility_id == scoped_facility_id)
        )
    pending_transfers = redist_q.count()

    proc_q = db.query(ProcurementRecommendation).filter(ProcurementRecommendation.status == "recommended")
    if scoped_facility_id is not None:
        proc_q = proc_q.filter(ProcurementRecommendation.facility_id == scoped_facility_id)
    procurement_recs = proc_q.count()

    # Surplus inventory count (items with > 25 days cover)
    surplus_count = sum(1 for p in preds if p["days_to_stockout"] > 25.0)

    redist_live = solve_redistribution_milp(
        db=db,
        demand_forecast_map=live["demand_14d_map"],
        stockout_risk_map=live["stockout_risk_map"],
    )
    suppliers = db.query(Supplier).all()
    avg_rel = float(np.mean([s.reliability_score for s in suppliers])) if suppliers else 0.9
    resilience = compute_network_resilience_score(
        stockout_predictions=preds,
        expiry_summary=expiry["summary"],
        total_inventory_units=live["total_usable_units"],
        redistribution_summary=redist_live,
        avg_supplier_reliability=avg_rel,
    )

    # Category stock distribution for dashboard charts
    cat_rows = (
        db.query(Medicine.category, func.coalesce(func.sum(Inventory.quantity_on_hand), 0))
        .join(Inventory, Inventory.medicine_id == Medicine.id)
    )
    if scoped_facility_id is not None:
        cat_rows = cat_rows.filter(Inventory.facility_id == scoped_facility_id)
    cat_agg = cat_rows.group_by(Medicine.category).all()

    risk_distribution = {
        "Critical": critical_alerts,
        "High": high_risk_count,
        "Medium": sum(1 for p in preds if p["risk_category"] == "Medium"),
        "Low": sum(1 for p in preds if p["risk_category"] == "Low"),
    }

    payload = {
        "kpis": {
            "total_facilities": total_facilities,
            "total_medicines": total_medicines,
            "total_stock": total_stock,
            "critical_shortage_alerts": critical_alerts,
            "high_risk_medicines": high_risk_count,
            "near_expiry_batches": near_expiry_batches,
            "surplus_inventory_lines": surplus_count,
            "pending_transfer_proposals": pending_transfers,
            "procurement_recommendations": procurement_recs,
            "network_resilience_score": resilience["overall_score"],
            "resilience_band": resilience["resilience_band"],
        },
        "resilience": resilience,
        "risk_distribution": [{"name": k, "count": v} for k, v in risk_distribution.items()],
        "category_stock": [{"category": c, "units": int(u)} for c, u in cat_agg],
        "top_stockout_alerts": preds[:8],
        "top_expiry_alerts": expiry["batches"][:6],
        "top_redistribution_proposals": redist_live["recommendations"][:5],
    }
    set_cached_dashboard(scoped_facility_id, payload)
    return payload


@router.get("/inventory")
def get_inventory_report(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return batch-level inventory valuation report scoped to authorized facilities."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    q = (
        db.query(Facility.name, Medicine.sku, Medicine.name, Medicine.category, MedicineBatch.batch_number, MedicineBatch.expiry_date, Inventory.quantity_on_hand, Inventory.safety_stock)
        .join(Facility, Facility.id == Inventory.facility_id)
        .join(Medicine, Medicine.id == Inventory.medicine_id)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
    )
    if scoped_facility_id is not None:
        q = q.filter(Inventory.facility_id == scoped_facility_id)
    rows = q.order_by(Facility.name.asc(), Medicine.name.asc()).all()
    return {
        "rows": [
            {
                "facility_name": r[0],
                "sku": r[1],
                "medicine_name": r[2],
                "category": r[3],
                "batch_number": r[4],
                "expiry_date": r[5].isoformat(),
                "quantity_on_hand": r[6],
                "safety_stock": r[7],
            }
            for r in rows
        ]
    }


@router.get("/stockout")
def get_stockout_report(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return live ML stockout risk report scoped to authorized facilities."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    live = compute_live_predictions(db, facility_id=scoped_facility_id)
    return {"rows": live["stockout_predictions"]}


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return immutable security and inventory audit logs for authorized reviewers."""
    perms = current_user.role.permissions_json if current_user.role else {}
    if not perms.get("view_audit_logs", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for audit logs.")
    q = db.query(AuditLog).order_by(AuditLog.created_at.desc())
    if not perms.get("cross_facility", False):
        q = q.filter(AuditLog.facility_id == current_user.facility_id)
    logs = q.limit(limit).all()
    return {
        "logs": [
            {
                "id": l.id,
                "user_email": l.user_email,
                "role_name": l.role_name,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "facility_id": l.facility_id,
                "ip_address": l.ip_address,
                "details": l.details_json,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/export/csv")
def export_report_csv(
    report_type: str = Query(default="stockout", pattern="^(stockout|inventory|expiry|procurement)$"),
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream CWE-1236 sanitized CSV reports for stockout, inventory, expiry, or procurement."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if report_type == "stockout":
        live = compute_live_predictions(db, facility_id=scoped_facility_id)
        _write_safe_row(writer, ["Facility", "Medicine", "SKU", "Current Stock", "Avg Daily Demand", "Probability", "Risk Category", "Days to Stockout", "Expected 14d Shortage"])
        for p in live["stockout_predictions"]:
            _write_safe_row(writer, [p["facility_name"], p["medicine_name"], p["medicine_sku"], p["current_stock"], p["avg_daily_consumption"], p["stockout_probability"], p["risk_category"], p["days_to_stockout"], p["expected_shortage_qty"]])
    elif report_type == "expiry":
        exp = analyze_expiry_risks(db, facility_id=scoped_facility_id)
        _write_safe_row(writer, ["Facility", "Medicine", "Batch", "Qty", "Expiry Date", "Remaining Days", "Bucket", "Expected Wastage Units", "Expected Wastage USD"])
        for b in exp["batches"]:
            _write_safe_row(writer, [b["facility_name"], b["medicine_name"], b["batch_number"], b["quantity_on_hand"], b["expiry_date"], b["remaining_days"], b["expiry_bucket"], b["expected_wastage_units"], b["expected_wastage_value"]])
    elif report_type == "procurement":
        q = db.query(ProcurementRecommendation)
        if scoped_facility_id is not None:
            q = q.filter(ProcurementRecommendation.facility_id == scoped_facility_id)
        facs = {f.id: f.name for f in db.query(Facility).all()}
        meds = {m.id: m.name for m in db.query(Medicine).all()}
        _write_safe_row(writer, ["Facility", "Medicine", "Recommended Qty", "Priority", "Estimated Cost USD", "Suggested Date", "Status"])
        for r in q.all():
            _write_safe_row(writer, [facs.get(r.facility_id, ""), meds.get(r.medicine_id, ""), r.recommended_qty, r.priority, r.estimated_cost, r.suggested_order_date.isoformat(), r.status])
    else:
        inv_rep = get_inventory_report(facility_id=scoped_facility_id, current_user=current_user, db=db)
        _write_safe_row(writer, ["Facility", "SKU", "Medicine", "Category", "Batch", "Expiry Date", "Qty On Hand", "Safety Stock"])
        for r in inv_rep["rows"]:
            _write_safe_row(writer, [r["facility_name"], r["sku"], r["medicine_name"], r["category"], r["batch_number"], r["expiry_date"], r["quantity_on_hand"], r["safety_stock"]])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=medisync_{report_type}_report.csv"},
    )


@router.get("/export/pdf")
def export_executive_pdf(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate and stream an executive PDF brief with KPIs, alerts, and transfer proposals."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    dash = get_dashboard_report(facility_id=scoped_facility_id, current_user=current_user, db=db)
    kpis = dash["kpis"]

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 750
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "MediSync AI — Healthcare Supply Intelligence Executive Report")
    y -= 22
    c.setFont("Helvetica", 10)
    c.drawString(50, y, f"Generated for: {current_user.full_name} ({current_user.role.name if current_user.role else 'User'})")
    y -= 24

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Network KPIs & Resilience Score")
    y -= 18
    c.setFont("Helvetica", 10)
    lines = [
        f"Facilities Monitored: {kpis['total_facilities']}   |   Total Medicines: {kpis['total_medicines']}   |   Total Stock Units: {kpis['total_stock']:,}",
        f"Critical Shortage Alerts: {kpis['critical_shortage_alerts']}   |   High-Risk Lines: {kpis['high_risk_medicines']}   |   Near-Expiry Batches: {kpis['near_expiry_batches']}",
        f"Pending Redistribution Proposals: {kpis['pending_transfer_proposals']}   |   Procurement Recommendations: {kpis['procurement_recommendations']}",
        f"Network Resilience Score: {kpis['network_resilience_score']} / 100 ({kpis['resilience_band']})",
    ]
    for line in lines:
        c.drawString(50, y, line)
        y -= 16

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Top Stockout Risk Alerts (ML + SHAP)")
    y -= 16
    c.setFont("Helvetica", 9)
    for item in dash["top_stockout_alerts"][:10]:
        text = f"[{item['risk_category']}] {item['facility_name']} - {item['medicine_name']}: {item['current_stock']} units ({item['days_to_stockout']}d cover, P={item['stockout_probability']:.2f})"
        c.drawString(50, y, text[:105])
        y -= 14

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Top Smart Redistribution Proposals (MILP Optimizer)")
    y -= 16
    c.setFont("Helvetica", 9)
    for rec in dash["top_redistribution_proposals"][:6]:
        text = f"{rec['medicine_name']} ({rec['recommended_qty']} units): {rec['source_facility_name']} -> {rec['destination_facility_name']} (Cost ${rec['transport_cost']:.2f})"
        c.drawString(50, y, text[:105])
        y -= 14

    c.showPage()
    c.save()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=medisync_executive_report.pdf"},
    )
