from datetime import date, datetime, timedelta, timezone
import math
from typing import Dict, List, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.domain import (
    AuditLog,
    ConsumptionHistory,
    Facility,
    IncomingShipment,
    Inventory,
    Medicine,
    MedicineBatch,
    PurchaseOrder,
    Role,
    StockMovement,
    Supplier,
    TransportRoute,
    User,
)


ROLES_DATA = [
    {
        "name": "System Administrator",
        "description": "Full platform governance across all healthcare facilities, ML training, and security audits.",
        "permissions_json": {
            "cross_facility": True,
            "manage_facilities": True,
            "manage_inventory": True,
            "train_models": True,
            "approve_transfers": True,
            "approve_procurement": True,
            "run_simulations": True,
            "view_audit_logs": True,
        },
    },
    {
        "name": "Hospital Administrator",
        "description": "Facility executive overseeing clinical supply continuity, approvals, and simulations for assigned hospital.",
        "permissions_json": {
            "cross_facility": False,
            "manage_facilities": True,
            "manage_inventory": True,
            "train_models": False,
            "approve_transfers": True,
            "approve_procurement": True,
            "run_simulations": True,
            "view_audit_logs": True,
        },
    },
    {
        "name": "Inventory Manager",
        "description": "Pharmacist or supply manager maintaining batch stock, expiry monitoring, and transfer requests.",
        "permissions_json": {
            "cross_facility": False,
            "manage_facilities": False,
            "manage_inventory": True,
            "train_models": False,
            "approve_transfers": False,
            "approve_procurement": False,
            "run_simulations": True,
            "view_audit_logs": False,
        },
    },
    {
        "name": "Authorized Staff",
        "description": "Clinical and operational staff with read access to facility inventory, forecasts, and assistant.",
        "permissions_json": {
            "cross_facility": False,
            "manage_facilities": False,
            "manage_inventory": False,
            "train_models": False,
            "approve_transfers": False,
            "approve_procurement": False,
            "run_simulations": False,
            "view_audit_logs": False,
        },
    },
]

FACILITIES_DATA = [
    {
        "code": "FAC-MUM-01",
        "name": "Metro Apex Tertiary Hospital",
        "facility_type": "Tertiary Referral Hospital",
        "city": "Mumbai",
        "state": "Maharashtra",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "bed_capacity": 650,
        "storage_capacity_units": 180000,
    },
    {
        "code": "FAC-PUN-02",
        "name": "Sahyadri Regional Medical Center",
        "facility_type": "Regional Medical Center",
        "city": "Pune",
        "state": "Maharashtra",
        "latitude": 18.5204,
        "longitude": 73.8567,
        "bed_capacity": 420,
        "storage_capacity_units": 140000,
    },
    {
        "code": "FAC-NAG-03",
        "name": "Vidarbha District General Hospital",
        "facility_type": "District General Hospital",
        "city": "Nagpur",
        "state": "Maharashtra",
        "latitude": 21.1458,
        "longitude": 79.0882,
        "bed_capacity": 280,
        "storage_capacity_units": 95000,
    },
    {
        "code": "FAC-NAS-04",
        "name": "Godavari Trauma & Emergency Center",
        "facility_type": "Trauma & Emergency Center",
        "city": "Nashik",
        "state": "Maharashtra",
        "latitude": 19.9975,
        "longitude": 73.7898,
        "bed_capacity": 220,
        "storage_capacity_units": 85000,
    },
    {
        "code": "FAC-THN-05",
        "name": "Konkan Community Health Hub",
        "facility_type": "Community Health Hub",
        "city": "Thane",
        "state": "Maharashtra",
        "latitude": 19.2183,
        "longitude": 72.9781,
        "bed_capacity": 160,
        "storage_capacity_units": 70000,
    },
    {
        "code": "FAC-BHI-06",
        "name": "Central BioMed Distribution Hub",
        "facility_type": "Regional Cold-Chain Warehouse",
        "city": "Bhiwandi",
        "state": "Maharashtra",
        "latitude": 19.2813,
        "longitude": 73.0483,
        "bed_capacity": 0,
        "storage_capacity_units": 450000,
    },
]

SUPPLIERS_DATA = [
    {"code": "SUP-01", "name": "Cipla Critical Care Logistics", "contact_email": "supply@ciplacare.example", "lead_time_days": 5, "reliability_score": 0.95, "on_time_rate": 0.94, "region": "West India"},
    {"code": "SUP-02", "name": "Sun Pharma Institutional", "contact_email": "orders@suninst.example", "lead_time_days": 7, "reliability_score": 0.91, "on_time_rate": 0.89, "region": "West India"},
    {"code": "SUP-03", "name": "Dr. Reddy's Hospital Supply", "contact_email": "hosp@drreddys.example", "lead_time_days": 9, "reliability_score": 0.86, "on_time_rate": 0.84, "region": "South India"},
    {"code": "SUP-04", "name": "Biocon Biologics ColdChain", "contact_email": "coldchain@biocon.example", "lead_time_days": 11, "reliability_score": 0.82, "on_time_rate": 0.79, "region": "South India"},
    {"code": "SUP-05", "name": "Lupin Essential Generics", "contact_email": "dispatch@lupin.example", "lead_time_days": 4, "reliability_score": 0.96, "on_time_rate": 0.95, "region": "West India"},
    {"code": "SUP-06", "name": "Bharat Biotech Emergency", "contact_email": "stat@bharatbio.example", "lead_time_days": 13, "reliability_score": 0.78, "on_time_rate": 0.75, "region": "Central India"},
]

# 32 essential medicines across 8 therapeutic categories
MEDICINES_DATA = [
    ("MED-001", "Meropenem 1g IV", "Meropenem", "Critical Care", "Vial", "1g", "vials", 18.50, "Ambient (15-25C)", True, 60, 540, 0, 14.0),
    ("MED-002", "Norepinephrine 4mg/4mL", "Norepinephrine Bitartrate", "Critical Care", "Ampoule", "4mg/4mL", "ampoules", 12.20, "Ambient (15-25C)", True, 80, 365, 0, 12.0),
    ("MED-003", "Epinephrine 1mg/mL", "Adrenaline", "Emergency", "Ampoule", "1mg/mL", "ampoules", 4.80, "Ambient (15-25C)", True, 100, 365, 5, 16.0),
    ("MED-004", "Piperacillin-Tazobactam 4.5g", "Piperacillin/Tazobactam", "Antibiotics", "Vial", "4.5g", "vials", 11.40, "Ambient (15-25C)", True, 80, 540, 1, 18.0),
    ("MED-005", "Vancomycin 1g IV", "Vancomycin HCl", "Antibiotics", "Vial", "1g", "vials", 14.00, "Ambient (15-25C)", True, 60, 540, 2, 11.0),
    ("MED-006", "Ceftriaxone 1g IV", "Ceftriaxone Sodium", "Antibiotics", "Vial", "1g", "vials", 3.20, "Ambient (15-25C)", False, 150, 730, 4, 28.0),
    ("MED-007", "Azithromycin 500mg", "Azithromycin", "Antibiotics", "Tablet", "500mg", "tablets", 0.95, "Ambient (15-25C)", False, 250, 730, 4, 34.0),
    ("MED-008", "Insulin Glargine 100 IU/mL", "Insulin Glargine", "Endocrinology", "Pen", "100 IU/mL", "pens", 22.00, "Cold Chain (2-8C)", True, 50, 270, 3, 15.0),
    ("MED-009", "Regular Human Insulin", "Insulin Human", "Endocrinology", "Vial", "40 IU/mL", "vials", 9.60, "Cold Chain (2-8C)", True, 60, 300, 3, 13.0),
    ("MED-010", "Metformin 500mg SR", "Metformin HCl", "Endocrinology", "Tablet", "500mg", "tablets", 0.25, "Ambient (15-25C)", False, 500, 900, 4, 48.0),
    ("MED-011", "Heparin Sodium 5000 IU", "Heparin Sodium", "Cardiovascular", "Vial", "5000 IU/mL", "vials", 6.40, "Ambient (15-25C)", True, 100, 540, 1, 19.0),
    ("MED-012", "Enoxaparin 40mg/0.4mL", "Enoxaparin Sodium", "Cardiovascular", "Prefilled Syringe", "40mg", "syringes", 8.90, "Ambient (15-25C)", True, 80, 540, 2, 16.0),
    ("MED-013", "Atorvastatin 20mg", "Atorvastatin Calcium", "Cardiovascular", "Tablet", "20mg", "tablets", 0.35, "Ambient (15-25C)", False, 400, 900, 4, 42.0),
    ("MED-014", "Clopidogrel 75mg", "Clopidogrel Bisulfate", "Cardiovascular", "Tablet", "75mg", "tablets", 0.45, "Ambient (15-25C)", False, 350, 900, 1, 35.0),
    ("MED-015", "Amiodarone 150mg/3mL", "Amiodarone HCl", "Cardiovascular", "Ampoule", "150mg", "ampoules", 5.20, "Ambient (15-25C)", True, 60, 540, 2, 9.0),
    ("MED-016", "Salbutamol Nebulizer 2.5mg", "Albuterol Sulfate", "Respiratory", "Respule", "2.5mg/2.5mL", "respules", 1.10, "Ambient (15-25C)", True, 200, 540, 0, 26.0),
    ("MED-017", "Budesonide 0.5mg Neb", "Budesonide", "Respiratory", "Respule", "0.5mg/2mL", "respules", 1.85, "Ambient (15-25C)", False, 160, 540, 0, 20.0),
    ("MED-018", "Montelukast 10mg", "Montelukast Sodium", "Respiratory", "Tablet", "10mg", "tablets", 0.55, "Ambient (15-25C)", False, 300, 730, 4, 24.0),
    ("MED-019", "Propofol 1% 20mL", "Propofol", "Critical Care", "Vial", "10mg/mL", "vials", 7.80, "Ambient (15-25C)", True, 80, 365, 1, 14.0),
    ("MED-020", "Midazolam 5mg/5mL", "Midazolam", "Critical Care", "Ampoule", "1mg/mL", "ampoules", 3.90, "Ambient (15-25C)", True, 100, 540, 2, 15.0),
    ("MED-021", "Atropine Sulfate 0.6mg", "Atropine", "Emergency", "Ampoule", "0.6mg/mL", "ampoules", 1.60, "Ambient (15-25C)", True, 120, 540, 5, 13.0),
    ("MED-022", "Naloxone 0.4mg/mL", "Naloxone HCl", "Emergency", "Ampoule", "0.4mg/mL", "ampoules", 9.40, "Ambient (15-25C)", True, 50, 540, 5, 7.0),
    ("MED-023", "Tranexamic Acid 500mg/5mL", "Tranexamic Acid", "Emergency", "Ampoule", "500mg", "ampoules", 3.10, "Ambient (15-25C)", True, 100, 730, 1, 17.0),
    ("MED-024", "Paracetamol 1g IV", "Acetaminophen", "Analgesics", "Infusion Bottle", "1000mg/100mL", "bottles", 2.40, "Ambient (15-25C)", False, 200, 730, 4, 38.0),
    ("MED-025", "Morphine Sulfate 10mg/mL", "Morphine Sulfate", "Analgesics", "Ampoule", "10mg/mL", "ampoules", 5.50, "Controlled Ambient", True, 60, 540, 2, 10.0),
    ("MED-026", "Ketorolac 30mg/mL", "Ketorolac Tromethamine", "Analgesics", "Ampoule", "30mg/mL", "ampoules", 1.75, "Ambient (15-25C)", False, 150, 730, 4, 21.0),
    ("MED-027", "Remdesivir 100mg IV", "Remdesivir", "Antivirals", "Vial", "100mg", "vials", 34.00, "Cold Chain (2-8C)", True, 40, 365, 3, 8.0),
    ("MED-028", "Oseltamivir 75mg", "Oseltamivir Phosphate", "Antivirals", "Capsule", "75mg", "capsules", 2.60, "Ambient (15-25C)", False, 150, 730, 0, 14.0),
    ("MED-029", "Furosemide 20mg/2mL", "Furosemide", "Cardiovascular", "Ampoule", "10mg/mL", "ampoules", 1.25, "Ambient (15-25C)", True, 160, 730, 4, 27.0),
    ("MED-030", "Pantoprazole 40mg IV", "Pantoprazole Sodium", "Critical Care", "Vial", "40mg", "vials", 2.15, "Ambient (15-25C)", False, 200, 730, 1, 31.0),
    ("MED-031", "Dexamethasone 4mg/mL", "Dexamethasone", "Respiratory", "Vial", "4mg/mL", "vials", 1.90, "Ambient (15-25C)", True, 150, 730, 0, 25.0),
    ("MED-032", "Levetiracetam 500mg IV", "Levetiracetam", "Emergency", "Vial", "500mg/5mL", "vials", 6.80, "Ambient (15-25C)", True, 80, 540, 2, 12.0),
]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 1)


def seed_database(db: Session, seed: int = 42, history_days: int = 400) -> Dict[str, int]:
    """Idempotently populate synthetic healthcare supply-chain dataset with fixed seed."""
    if db.query(Facility).count() > 0:
        return {
            "facilities": db.query(Facility).count(),
            "medicines": db.query(Medicine).count(),
            "consumption_rows": db.query(ConsumptionHistory).count(),
            "inventory_rows": db.query(Inventory).count(),
        }

    rng = np.random.default_rng(seed)
    today = date.today()

    # 1. Roles
    roles: Dict[str, Role] = {}
    for rdata in ROLES_DATA:
        role = Role(**rdata)
        db.add(role)
        roles[rdata["name"]] = role
    db.flush()

    # 2. Facilities
    facilities: List[Facility] = []
    for fdata in FACILITIES_DATA:
        fac = Facility(**fdata)
        db.add(fac)
        facilities.append(fac)
    db.flush()

    # 3. Users (RBAC + facility isolation)
    demo_users = [
        ("admin@medisync.ai", "Dr. Aarav Mehta", "Admin@1234", "System Administrator", None),
        ("director.mumbai@medisync.ai", "Dr. Priya Deshmukh", "Hospital@1234", "Hospital Administrator", facilities[0].id),
        ("director.pune@medisync.ai", "Dr. Rohan Kulkarni", "Hospital@1234", "Hospital Administrator", facilities[1].id),
        ("inventory.nagpur@medisync.ai", "Sneha Joshi", "Inventory@1234", "Inventory Manager", facilities[2].id),
        ("staff.nashik@medisync.ai", "Vikram Patil", "Staff@1234", "Authorized Staff", facilities[3].id),
    ]
    admin_user = None
    for email, name, pwd, rname, fid in demo_users:
        user = User(
            email=email,
            full_name=name,
            hashed_password=hash_password(pwd),
            role_id=roles[rname].id,
            facility_id=fid,
            is_active=True,
        )
        db.add(user)
        if rname == "System Administrator":
            admin_user = user
    db.flush()

    # 4. Suppliers
    suppliers: List[Supplier] = []
    for sdata in SUPPLIERS_DATA:
        sup = Supplier(**sdata)
        db.add(sup)
        suppliers.append(sup)
    db.flush()

    # 5. Medicines
    medicines: List[Medicine] = []
    base_demand_map: Dict[int, float] = {}
    for sku, name, gen, cat, form, strength, uom, cost, temp, crit, moq, shelf, sup_idx, base_dem in MEDICINES_DATA:
        med = Medicine(
            sku=sku,
            name=name,
            generic_name=gen,
            category=cat,
            dosage_form=form,
            strength=strength,
            unit_of_measure=uom,
            unit_cost=cost,
            storage_temp=temp,
            is_critical=crit,
            min_order_qty=moq,
            shelf_life_days=shelf,
            primary_supplier_id=suppliers[sup_idx].id,
        )
        db.add(med)
        db.flush()
        medicines.append(med)
        base_demand_map[med.id] = base_dem

    # 6. Transport Routes (bidirectional network)
    for i, src in enumerate(facilities):
        for j, dst in enumerate(facilities):
            if i == j:
                continue
            km = max(18.0, _haversine_km(src.latitude, src.longitude, dst.latitude, dst.longitude))
            transit_hours = round(max(1.5, km / 46.0 + 0.8), 1)
            cost_per_unit = round(0.18 + km * 0.0045, 2)
            max_cap = 1200 if src.code == "FAC-BHI-06" else 600
            db.add(
                TransportRoute(
                    source_facility_id=src.id,
                    destination_facility_id=dst.id,
                    distance_km=km,
                    transit_time_hours=transit_hours,
                    cost_per_unit=cost_per_unit,
                    max_capacity_units=max_cap,
                    cold_chain_capable=True,
                )
            )
    db.flush()

    # 7. Historical Daily Consumption (400 days) + realistic stock trajectory
    facility_scale = {
        "FAC-MUM-01": 1.45,
        "FAC-PUN-02": 1.05,
        "FAC-NAG-03": 0.82,
        "FAC-NAS-04": 0.72,
        "FAC-THN-05": 0.55,
        "FAC-BHI-06": 0.35,  # Distribution hub has low local bedside consumption, mostly transfer stock
    }

    start_date = today - timedelta(days=history_days)
    cons_records: List[ConsumptionHistory] = []
    latest_avg_demand: Dict[Tuple[int, int], float] = {}

    for fac in facilities:
        f_scale = facility_scale[fac.code]
        for m_idx, med in enumerate(medicines):
            base = base_demand_map[med.id] * f_scale
            sup = suppliers[[s.id for s in suppliers].index(med.primary_supplier_id)]

            # Category seasonality phase
            season_amp = 0.24 if med.category in ("Respiratory", "Antibiotics", "Antivirals") else 0.12
            season_phase = (m_idx * 0.4) % (2 * math.pi)
            trend_slope = 0.00075 if (med.sku in ("MED-001", "MED-002", "MED-008") and fac.code == "FAC-MUM-01") else 0.00018

            # Simulated running inventory for realistic stockout labels in historical data
            safety = max(15, int(round(base * 4.5)))
            reorder_pt = int(round(base * (sup.lead_time_days + 4.5)))
            running_stock = int(round(base * 20))
            pending_delivery_day = -1
            pending_delivery_qty = 0

            recent_30: List[int] = []
            for d_offset in range(history_days):
                curr_date = start_date + timedelta(days=d_offset)
                dow = curr_date.weekday()
                dow_factor = 1.10 if dow in (0, 1, 2, 3) else (1.02 if dow == 4 else (0.90 if dow == 5 else 0.78))
                seasonal_factor = 1.0 + season_amp * math.sin(2 * math.pi * (curr_date.timetuple().tm_yday / 365.0) + season_phase)
                trend_factor = 1.0 + trend_slope * d_offset

                # Occasional realistic surge event (~2.5% chance)
                is_surge = rng.random() < 0.025
                surge_mult = float(rng.uniform(1.55, 2.25)) if is_surge else 1.0

                mean_demand = max(1.0, base * dow_factor * seasonal_factor * trend_factor * surge_mult)
                demand_qty = int(max(0, rng.poisson(lam=mean_demand)))

                # Receive pending order if scheduled
                if d_offset == pending_delivery_day:
                    running_stock += pending_delivery_qty
                    pending_delivery_day = -1
                    pending_delivery_qty = 0

                actual_dispensed = min(running_stock, demand_qty)
                running_stock -= actual_dispensed
                had_stockout = running_stock == 0 and demand_qty > actual_dispensed

                # Trigger historical replenishment with realistic supplier delay probability
                if running_stock <= reorder_pt and pending_delivery_day == -1:
                    delay = int(rng.integers(0, 6)) if rng.random() > sup.on_time_rate else 0
                    pending_delivery_day = d_offset + sup.lead_time_days + delay
                    pending_delivery_qty = max(med.min_order_qty, int(round(base * 18)))

                cons_records.append(
                    ConsumptionHistory(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        consumption_date=curr_date,
                        quantity_consumed=demand_qty,
                        stock_at_day_end=running_stock,
                        had_stockout=had_stockout,
                        is_anomaly=is_surge,
                    )
                )
                if d_offset >= history_days - 30:
                    recent_30.append(demand_qty)

            latest_avg_demand[(fac.id, med.id)] = float(np.mean(recent_30)) if recent_30 else base

    db.bulk_save_objects(cons_records)
    db.flush()

    # 8. Medicine Batches, Current Inventory & Competition Demonstration Scenario
    demo_overrides: Dict[Tuple[str, str], dict] = {
        # STEP 1-9 Competition Demo Core Scenario:
        # Mumbai critical shortage of Meropenem + Pune surplus near-expiry batch
        ("FAC-MUM-01", "MED-001"): {"qty_primary": 38, "exp_days_primary": 180, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "CRITICAL_SHORTAGE"},
        ("FAC-PUN-02", "MED-001"): {"qty_primary": 220, "exp_days_primary": 14, "qty_secondary": 240, "exp_days_secondary": 210, "demo_tag": "SURPLUS_NEAR_EXPIRY"},
        ("FAC-BHI-06", "MED-001"): {"qty_primary": 310, "exp_days_primary": 260, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "WAREHOUSE_RESERVE"},
        # Insulin Glargine: Nagpur critical, Thane surplus near-expiry
        ("FAC-NAG-03", "MED-008"): {"qty_primary": 22, "exp_days_primary": 120, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "CRITICAL_SHORTAGE"},
        ("FAC-THN-05", "MED-008"): {"qty_primary": 165, "exp_days_primary": 18, "qty_secondary": 110, "exp_days_secondary": 190, "demo_tag": "SURPLUS_NEAR_EXPIRY"},
        # Epinephrine: Nashik high risk with delayed incoming PO
        ("FAC-NAS-04", "MED-003"): {"qty_primary": 36, "exp_days_primary": 150, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "HIGH_RISK_DELAY"},
        ("FAC-BHI-06", "MED-003"): {"qty_primary": 380, "exp_days_primary": 240, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "WAREHOUSE_RESERVE"},
        # Norepinephrine: Mumbai low cover, Pune excess
        ("FAC-MUM-01", "MED-002"): {"qty_primary": 44, "exp_days_primary": 95, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "HIGH_RISK"},
        ("FAC-PUN-02", "MED-002"): {"qty_primary": 140, "exp_days_primary": 22, "qty_secondary": 190, "exp_days_secondary": 220, "demo_tag": "SURPLUS_NEAR_EXPIRY"},
        # Vancomycin: Nagpur near-expiry alert (6 days)
        ("FAC-NAG-03", "MED-005"): {"qty_primary": 95, "exp_days_primary": 6, "qty_secondary": 80, "exp_days_secondary": 180, "demo_tag": "URGENT_EXPIRY_7D"},
        # Remdesivir: Nashik critical, Mumbai surplus
        ("FAC-NAS-04", "MED-027"): {"qty_primary": 9, "exp_days_primary": 140, "qty_secondary": 0, "exp_days_secondary": 0, "demo_tag": "CRITICAL_SHORTAGE"},
        ("FAC-MUM-01", "MED-027"): {"qty_primary": 135, "exp_days_primary": 27, "qty_secondary": 95, "exp_days_secondary": 240, "demo_tag": "SURPLUS_NEAR_EXPIRY"},
    }

    batch_counter = 1
    inv_rows: List[Inventory] = []
    movement_rows: List[StockMovement] = []

    for fac in facilities:
        for med in medicines:
            avg_d = max(1.0, latest_avg_demand[(fac.id, med.id)])
            sup = suppliers[[s.id for s in suppliers].index(med.primary_supplier_id)]
            safety = max(12, int(round(avg_d * 5.0)))
            reorder_pt = int(round(avg_d * (sup.lead_time_days + 5.0)))

            key = (fac.code, med.sku)
            if key in demo_overrides:
                ov = demo_overrides[key]
                specs = [(ov["qty_primary"], ov["exp_days_primary"])]
                if ov["qty_secondary"] > 0:
                    specs.append((ov["qty_secondary"], ov["exp_days_secondary"]))
            else:
                # Realistic distribution across healthy, tight, surplus, and near-expiry inventory
                roll = rng.random()
                if fac.code == "FAC-BHI-06":
                    q1 = int(round(avg_d * rng.uniform(45, 85)))
                    specs = [(q1, int(rng.integers(140, 360)))]
                elif roll < 0.10:
                    # Tight / low stock
                    q1 = max(5, int(round(avg_d * rng.uniform(2.2, 4.8))))
                    specs = [(q1, int(rng.integers(90, 260)))]
                elif roll < 0.22:
                    # Near-expiry batch (10-28 days) + fresh batch
                    q1 = int(round(avg_d * rng.uniform(14, 26)))
                    q2 = int(round(avg_d * rng.uniform(12, 20)))
                    specs = [(q1, int(rng.integers(10, 29))), (q2, int(rng.integers(150, 320)))]
                else:
                    # Healthy multi-batch stock
                    q1 = int(round(avg_d * rng.uniform(12, 24)))
                    q2 = int(round(avg_d * rng.uniform(10, 18)))
                    specs = [(q1, int(rng.integers(95, 220))), (q2, int(rng.integers(240, 420)))]

            for idx_b, (qty, exp_days) in enumerate(specs):
                if qty <= 0:
                    continue
                b_code = f"BCH-{med.sku.replace('MED-', '')}-{fac.code.split('-')[1]}-{batch_counter:04d}"
                if key == ("FAC-PUN-02", "MED-001") and idx_b == 0:
                    b_code = "BCH-DEMO-MERO-EXP14"
                batch_counter += 1

                exp_dt = today + timedelta(days=int(exp_days))
                mfg_dt = exp_dt - timedelta(days=med.shelf_life_days)
                batch = MedicineBatch(
                    batch_number=b_code,
                    medicine_id=med.id,
                    supplier_id=sup.id,
                    manufactured_date=mfg_dt,
                    expiry_date=exp_dt,
                    unit_cost=med.unit_cost,
                    quality_status="approved",
                )
                db.add(batch)
                db.flush()

                inv_rows.append(
                    Inventory(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        batch_id=batch.id,
                        quantity_on_hand=int(qty),
                        reserved_quantity=0,
                        safety_stock=safety,
                        reorder_point=reorder_pt,
                    )
                )
                movement_rows.append(
                    StockMovement(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        batch_id=batch.id,
                        movement_type="receipt",
                        quantity_delta=int(qty),
                        reference_id=f"INIT-{b_code}",
                        notes="Initial verified batch balance",
                        performed_by_user_id=admin_user.id if admin_user else None,
                    )
                )

    db.bulk_save_objects(inv_rows)
    db.bulk_save_objects(movement_rows)
    db.flush()

    # 9. Purchase Orders & Incoming Shipments (including realistic delayed shipment for demo)
    po_specs = [
        ("PO-2026-1001", facilities[0].id, medicines[0].id, 180, "in_transit", 4, 3),  # Meropenem to Mumbai delayed
        ("PO-2026-1002", facilities[3].id, medicines[2].id, 150, "delayed", 6, 4),     # Epinephrine to Nashik delayed
        ("PO-2026-1003", facilities[2].id, medicines[5].id, 300, "confirmed", 5, 0),
        ("PO-2026-1004", facilities[1].id, medicines[10].id, 200, "in_transit", 2, 0),
        ("PO-2026-1005", facilities[4].id, medicines[15].id, 240, "confirmed", 4, 0),
    ]
    for po_num, fid, mid, qty, st, eta_days, delay in po_specs:
        med_obj = next(m for m in medicines if m.id == mid)
        po = PurchaseOrder(
            po_number=po_num,
            facility_id=fid,
            medicine_id=mid,
            supplier_id=med_obj.primary_supplier_id,
            quantity_ordered=qty,
            unit_cost=med_obj.unit_cost,
            total_cost=round(qty * med_obj.unit_cost, 2),
            status="confirmed" if st == "confirmed" else "in_transit",
            order_date=today - timedelta(days=4),
            expected_delivery_date=today + timedelta(days=eta_days),
            created_by_user_id=admin_user.id if admin_user else None,
        )
        db.add(po)
        db.flush()

        db.add(
            IncomingShipment(
                shipment_code=f"SHP-{po_num.split('-')[-1]}",
                purchase_order_id=po.id,
                facility_id=fid,
                medicine_id=mid,
                batch_number=f"BCH-INC-{po_num.split('-')[-1]}",
                quantity=qty,
                expiry_date=today + timedelta(days=360),
                expected_arrival_date=today + timedelta(days=eta_days),
                status=st,
                delay_days=delay,
            )
        )

    db.add(
        AuditLog(
            user_id=admin_user.id if admin_user else None,
            user_email=admin_user.email if admin_user else "system",
            role_name="System Administrator",
            action="SYSTEM_SEED_COMPLETE",
            resource_type="database",
            resource_id="initial",
            details_json={"seed": seed, "facilities": len(facilities), "medicines": len(medicines), "history_days": history_days},
        )
    )
    db.commit()

    return {
        "facilities": len(facilities),
        "medicines": len(medicines),
        "consumption_rows": len(cons_records),
        "inventory_rows": len(inv_rows),
    }
