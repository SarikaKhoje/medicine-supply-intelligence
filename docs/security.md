# MediSync AI — Security Architecture & Controls

## 1. Authentication, Cookie Session & Password Security
- **Argon2id Hashing**: Passwords hashed using `argon2-cffi` (`time_cost=2`, `memory_cost=65536`, `parallelism=2`).
- **JWT Session Tokens & HttpOnly Cookies**: Signed HS256 JWT tokens (`PyJWT`) carrying `sub`, `role`, `facility_id`, `iat`, `exp`, and `jti`. Login issues both an `HttpOnly` cookie (`medisync_access_token`, `SameSite=Lax` in dev, `SameSite=None; Secure` in production) and Bearer token; the frontend never stores JWTs in `localStorage`.
- **Persistent Server-Side Token Revocation**: `POST /api/auth/logout` revokes the token `jti` in both an in-memory cache and the persistent `revoked_tokens` database table, blocking reuse across restarts and workers.
- **Production Secret Guard**: `Settings.validate_production_secrets()` aborts startup in `ENVIRONMENT=production` if `JWT_SECRET_KEY` is left at the development default or shorter than 32 characters.

## 2. Role-Based Access Control (RBAC) & Facility Isolation
- **4 Roles**: `System Administrator`, `Hospital Administrator`, `Inventory Manager`, `Authorized Staff`.
- **Facility Isolation (`resolve_facility_scope`)**: Any non-System-Administrator attempting to read or modify another facility's inventory, forecasts, stockout alerts, transfers, or procurement recommendations receives `HTTP 403 Forbidden`.

## 3. API Hardening & Data Privacy
- **Input Validation**: Strict Pydantic v2 schemas (`EmailStr`, regex movement types, bounded numeric ranges).
- **SQL Injection Protection**: Parameterized SQLAlchemy ORM queries only; zero raw string interpolation.
- **Rate Limiting**: Thread-safe sliding window rate limiter (`180 req/min` global API, `20 req/min` auth login endpoint) returning `429 Too Many Requests` + `Retry-After`.
- **Security Headers**: `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Strict-Transport-Security` (production), and `Cache-Control: no-store` on auth routes.
- **Zero Patient PII**: Uses synthetic facility and medicine-level aggregate supply data only.
- **Audit Logging**: Login attempts, facility creations, stock adjustments, model retraining, transfer approvals/rejections, PO issuances, and simulations are logged in `audit_logs`.
