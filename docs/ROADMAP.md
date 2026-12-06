# AINUS delivery roadmap

## Stage 0 — Reproducible MVP baseline
- [x] FastAPI service and browser dashboard
- [x] Synthetic sensor event stream
- [x] ML anomaly and fault baseline
- [x] Per-asset rolling baseline
- [x] Contextual recommendations and human-review boundary
- [x] Feedback capture without automatic relabelling
- [x] Optional LSTM autoencoder research module
- [x] Tests, Docker and CI

## Stage 1 — Data and evaluation
- [x] Canonical sensor event schema v1.0 with source, tenant/site/asset identity, UTC timestamps, quality and extensible measurements
- [x] SQLite durable event storage, versioned migration, idempotency, indexes and atomic batch persistence
- [x] Strict CSV ingestion with row validation, line-level errors, duplicate detection and single-organization batch enforcement
- [x] Reproducible asset-held-out benchmark with fixed seed, majority baseline, Random Forest metrics, dataset checksum and report
- [x] PostgreSQL cloud replica adapter and idempotent SQLite outbox sync (Neon-compatible; requires user-provisioned free project)
- [x] Local SQLite snapshot utility with integrity check, checksum manifest and retention
- [x] Cloud PostgreSQL pg_dump utility with archive verification and retention\n- [ ] PostgreSQL/TimescaleDB production primary storage, tenant isolation and cloud migrations
- [ ] Configurable source-specific CSV mapping, unit normalization and richer data-quality profiles
- [ ] Repeated group cross-validation, temporal holdout and model/data registry

## Stage 2 — Real-time integrations
- [x] MQTT TLS subscriber with per-client credentials, fixed topic allowlist, payload bounds, QoS 1 manual ACK and durable rejection audit (unit tested; live broker not verified)
- [ ] Backpressure, retries, idempotency and dead-letter handling
- [x] Stored canonical-event to unit-aware ML inference adapter and demo API endpoint\n- [ ] Streaming persistence and replay
- [ ] Alert delivery, acknowledgement and escalation

## Stage 3 — Research-grade intelligence
- [ ] Train on licensed, documented industrial datasets
- [ ] Calibrate risk and uncertainty on held-out assets
- [ ] Compare global, per-asset and transfer-learning approaches
- [ ] Evaluate multimodal vibration/acoustic features
- [ ] Explainability and drift monitoring
- [ ] Independent validation with industrial partner data

## Stage 4 — Organization-ready product
- [ ] Authentication, RBAC and tenant isolation
- [ ] Asset registry, work orders and parts context
- [ ] Knowledge retrieval over approved manuals
- [ ] Role-aware explanations and recommendation workflow
- [ ] Audit, privacy, retention and export controls

## Stage 5 — Production readiness
- [ ] Threat model and security review
- [ ] Load, failure-recovery and resilience testing
- [ ] Model monitoring, rollback and human override
- [ ] Scheduled independent cloud backups and verified restore drills\n- [ ] Deployment runbooks, backups and disaster recovery
- [ ] Pilot acceptance criteria and operational support model

## Stage 6 — Multi-industry expansion
- [ ] Domain adapter interface and industry-specific schemas
- [ ] Validate one additional asset-heavy domain at a time
- [ ] Preserve tenant-specific models and data boundaries
- [ ] Re-run domain-shift and safety validation for each domain

A checklist item is complete only after implementation and verification. Future stages are not represented as shipped.
