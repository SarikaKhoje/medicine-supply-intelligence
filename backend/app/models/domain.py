from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """Return current UTC timestamp for SQLAlchemy column defaults."""
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    permissions_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    users: Mapped[list["User"]] = relationship("User", back_populates="role")


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(80), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    bed_capacity: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    storage_capacity_units: Mapped[int] = mapped_column(Integer, default=100000, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    facility_id: Mapped[Optional[int]] = mapped_column(ForeignKey("facilities.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    role: Mapped["Role"] = relationship("Role", back_populates="users")
    facility: Mapped[Optional["Facility"]] = relationship("Facility")


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(160), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False)
    on_time_rate: Mapped[float] = mapped_column(Float, nullable=False)
    region: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Medicine(Base):
    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    generic_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    dosage_form: Mapped[str] = mapped_column(String(64), nullable=False)
    strength: Mapped[str] = mapped_column(String(64), nullable=False)
    unit_of_measure: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    storage_temp: Mapped[str] = mapped_column(String(48), default="Ambient (15-25C)", nullable=False)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_order_qty: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)
    primary_supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    primary_supplier: Mapped["Supplier"] = relationship("Supplier")


class MedicineBatch(Base):
    __tablename__ = "medicine_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    batch_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    manufactured_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(32), default="approved", nullable=False)

    medicine: Mapped["Medicine"] = relationship("Medicine")
    supplier: Mapped["Supplier"] = relationship("Supplier")


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("facility_id", "medicine_id", "batch_id", name="uq_inv_fac_med_batch"),
        CheckConstraint("quantity_on_hand >= 0", name="ck_inv_non_negative"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inv_reserved_non_negative"),
        Index("ix_inv_facility_medicine", "facility_id", "medicine_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("medicine_batches.id"), nullable=False, index=True)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_point: Mapped[int] = mapped_column(Integer, nullable=False)
    last_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    facility: Mapped["Facility"] = relationship("Facility")
    medicine: Mapped["Medicine"] = relationship("Medicine")
    batch: Mapped["MedicineBatch"] = relationship("MedicineBatch")


class ConsumptionHistory(Base):
    __tablename__ = "consumption_history"
    __table_args__ = (
        UniqueConstraint("facility_id", "medicine_id", "consumption_date", name="uq_cons_fac_med_date"),
        Index("ix_cons_fac_med_date", "facility_id", "medicine_id", "consumption_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    consumption_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity_consumed: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_at_day_end: Mapped[int] = mapped_column(Integer, nullable=False)
    had_stockout: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    po_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    quantity_ordered: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    total_cost: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="confirmed", nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IncomingShipment(Base):
    __tablename__ = "incoming_shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    purchase_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("purchase_orders.id"), nullable=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    batch_number: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_arrival_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="in_transit", nullable=False)
    delay_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("medicine_batches.id"), nullable=True)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    performed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class TransportRoute(Base):
    __tablename__ = "transport_routes"
    __table_args__ = (
        UniqueConstraint("source_facility_id", "destination_facility_id", name="uq_route_src_dst"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    destination_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    transit_time_hours: Mapped[float] = mapped_column(Float, nullable=False)
    cost_per_unit: Mapped[float] = mapped_column(Float, nullable=False)
    max_capacity_units: Mapped[int] = mapped_column(Integer, nullable=False)
    cold_chain_capable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RedistributionRecommendation(Base):
    __tablename__ = "redistribution_recommendations"
    __table_args__ = (
        Index("ix_redist_status_benefit", "status", "net_benefit_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    destination_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False)
    batch_id: Mapped[int] = mapped_column(ForeignKey("medicine_batches.id"), nullable=False)
    recommended_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_arrival_hours: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_shortage_reduction: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_expiry_saved_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    transport_cost: Mapped[float] = mapped_column(Float, nullable=False)
    net_benefit_score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False)
    counterfactual_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="proposed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TransferProposal(Base):
    __tablename__ = "transfer_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    recommendation_id: Mapped[int] = mapped_column(ForeignKey("redistribution_recommendations.id"), nullable=False)
    source_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    destination_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False)
    batch_id: Mapped[int] = mapped_column(ForeignKey("medicine_batches.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending_approval", nullable=False)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ProcurementRecommendation(Base):
    __tablename__ = "procurement_recommendations"
    __table_args__ = (
        Index("ix_proc_status_risk", "status", "stockout_risk_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    forecast_demand_replenishment: Mapped[float] = mapped_column(Float, nullable=False)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    usable_inventory: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_incoming: Mapped[int] = mapped_column(Integer, nullable=False)
    recommended_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[str] = mapped_column(String(24), nullable=False)
    suggested_order_date: Mapped[date] = mapped_column(Date, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False)
    stockout_risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="recommended", nullable=False)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(48), nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    dataset_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    val_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    test_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feature_names_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PredictionRecord(Base):
    __tablename__ = "prediction_records"
    __table_args__ = (
        Index("ix_pred_fac_med_type", "facility_id", "medicine_id", "prediction_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), nullable=False)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), nullable=False, index=True)
    prediction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    upper_bound: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    risk_category: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    days_to_stockout: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    expected_shortage_qty: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    shap_explanation_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    facility_id: Mapped[Optional[int]] = mapped_column(ForeignKey("facilities.id"), nullable=True)
    medicine_id: Mapped[Optional[int]] = mapped_column(ForeignKey("medicines.id"), nullable=True)
    demand_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    supplier_delay_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stock_depletion_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transport_disruption_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    baseline_summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    simulated_summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    delta_summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    user_email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    role_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    facility_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
