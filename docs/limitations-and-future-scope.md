# MediSync AI — Known Limitations & Future Scope

## Known Limitations
1. **Synthetic Dataset**: Built on a seeded (`seed=42`) 400-day synthetic hospital network dataset rather than live hospital ERP/HL7 FHIR feeds.
2. **In-Memory Rate Limiter**: Current sliding-window rate limiter operates per worker process; horizontal multi-replica scaling should use Redis-backed rate limiting.
3. **Model Retraining Trigger**: Retraining runs synchronously via `/api/ai/train`; very large hospital networks (>1M rows) should offload training to Celery/RQ background workers.
4. **Resilience Score**: The Network Resilience Score is a transparent operational composite index designed for prioritization, not a standardized clinical accreditation metric.

## Future Improvements
- **HL7 FHIR / ERP Connectors**: Real-time ingestion from hospital pharmacy dispensing systems and distributor EDI feeds.
- **Cold-Chain IoT Telemetry**: Live temperature excursion alerts integrated into batch `quality_status` constraints inside the MILP optimizer.
- **Multi-Echelon Vehicle Routing**: Extend MILP redistribution with time-windowed vehicle routing across regional cold-chain fleets.
- **Automated Drift Detection**: Scheduled PSI/KS distribution drift monitoring to trigger automatic model retraining.
