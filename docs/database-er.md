# MediSync AI — Database Entity-Relationship Architecture

All 19 tables are managed via SQLAlchemy 2.0 ORM and Alembic migrations (`backend/alembic/versions/`), supporting PostgreSQL in production and SQLite (with `PRAGMA foreign_keys=ON` and WAL mode) for local development.

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    FACILITIES ||--o{ USERS : scopes
    FACILITIES ||--o{ INVENTORY : holds
    SUPPLIERS ||--o{ MEDICINES : supplies
    SUPPLIERS ||--o{ MEDICINE_BATCHES : produces
    MEDICINES ||--o{ MEDICINE_BATCHES : has
    MEDICINES ||--o{ INVENTORY : tracked_in
    MEDICINE_BATCHES ||--o{ INVENTORY : stocked_as
    FACILITIES ||--o{ CONSUMPTION_HISTORY : records
    MEDICINES ||--o{ CONSUMPTION_HISTORY : consumed
    FACILITIES ||--o{ TRANSPORT_ROUTES : connects
    FACILITIES ||--o{ PURCHASE_ORDERS : places
    MEDICINES ||--o{ PURCHASE_ORDERS : orders
    PURCHASE_ORDERS ||--o{ INCOMING_SHIPMENTS : fulfills
    REDISTRIBUTION_RECOMMENDATIONS ||--o{ TRANSFER_PROPOSALS : creates
    MODEL_VERSIONS ||--o{ PREDICTION_RECORDS : versions
    USERS ||--o{ AUDIT_LOGS : generates
    USERS ||--o{ SIMULATION_SCENARIOS : runs
```

## Core Tables & Constraints
- `inventory`: Unique `(facility_id, medicine_id, batch_id)`, `CHECK (quantity_on_hand >= 0)`, `CHECK (reserved_quantity >= 0)`, composite index `ix_inv_facility_medicine`.
- `consumption_history`: Unique `(facility_id, medicine_id, consumption_date)`, composite index `ix_cons_fac_med_date`.
- `transport_routes`: Unique `(source_facility_id, destination_facility_id)` storing `distance_km`, `transit_time_hours`, `cost_per_unit`, and `max_capacity_units`.
- `model_versions` & `prediction_records`: Full ML reproducibility, dataset split row counts, evaluation JSON, and SHAP explanation storage.
- `audit_logs`: Immutable operational and security trail recording user, role, action, resource, facility, and IP address.
