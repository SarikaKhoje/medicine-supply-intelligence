# MediSync AI — Security Architecture & Controls

## 1. Authentication & Password Security
- **Argon2id Hashing**: Passwords hashed using `argon2-cffi` (`time_cost=2`, `memory_cost=65536`, `parallelism=2`).
- **JWT Session Tokens**: Signed HS256 JWT tokens (`PyJWT`) carrying `sub`, `role`, `facility_id`, `iat`, `exp`, and `jti`.

## 2. Role-Based Access Control (RBAC) & Facility Isolation
- **4 Roles**: `System Administrator`, `Hospital Administrator`, `Inventory Manager`, `Authorized Staff`.
- **Facility Isolation (`resolve_facility_scope`)**: Any non-System-Administrator attempting to read or modify another facility's inventory, forecasts, stockout alerts, transfers, or procurement recommendations receives `HTTP 403 Forbidden`.

## 3. API Hardening & Data Privacy
- **Input Validation**: Strict Pydantic v2 schemas (`EmailStr`, regex movement types, bounded numeric ranges).
- **SQL Injection Protection**: Parameterized SQLAlchemy ORM queries only; zero raw string interpolation.
- **Rate Limiting**: Thread-safe sliding window rate limiter (`180 req/min` global API, `20 req/min` auth login endpoint) returning `429 Too Many Requests` + `Retry-After`.
- **Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Cache-Control: no-store` on auth routes.
- **Zero Patient PII**: Uses synthetic facility and medicine-level aggregate supply data only.
- **Audit Logging**: Login attempts, facility creations, stock adjustments, model retraining, transfer approvals/rejections, PO issuances, and simulations are logged in `audit_logs`.
