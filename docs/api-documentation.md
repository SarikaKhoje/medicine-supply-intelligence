# MediSync AI — REST API Reference

Interactive OpenAPI / Swagger UI is served automatically at `/docs` and ReDoc at `/redoc`.

## Endpoints Summary
- **System**: `GET /health`
- **Auth**: `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- **Facilities**: `GET /api/facilities`, `GET /api/facilities/network-directory`, `POST /api/facilities`, `GET /api/facilities/{id}`, `PATCH /api/facilities/{id}`
- **Inventory & Medicines**: `GET /api/medicines`, `GET /api/suppliers`, `GET /api/inventory`, `POST /api/inventory`, `GET /api/inventory/movements`
- **AI/ML**: `POST /api/ai/train`, `GET /api/ai/model-metrics`, `GET /api/ai/demand-forecast`, `GET /api/ai/stockout-predictions`, `GET /api/ai/expiry-risks`, `GET /api/ai/explanations`, `GET /api/ai/prediction-history`
- **Redistribution**: `POST /api/redistribution/optimize`, `GET /api/redistribution/recommendations`, `POST /api/redistribution/{id}/approve`, `POST /api/redistribution/{id}/reject`
- **Procurement**: `GET /api/procurement/recommendations`, `POST /api/procurement/{id}/approve`, `GET /api/procurement/purchase-orders`
- **Simulation & Assistant**: `POST /api/simulations/run`, `GET /api/simulations/history`, `POST /api/assistant/query`
- **Reports & Exports**: `GET /api/reports/dashboard`, `GET /api/reports/inventory`, `GET /api/reports/stockout`, `GET /api/reports/audit-logs`, `GET /api/reports/export/csv`, `GET /api/reports/export/pdf`
