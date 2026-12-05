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
- [ ] Canonical asset, observation, work-order and event schemas
- [ ] PostgreSQL/TimescaleDB storage and migrations
- [ ] CSV import, schema mapping and data-quality reports
- [ ] Machine-separated, time-ordered benchmark pipeline
- [ ] Model/data versioning and reproducible experiments

## Stage 2 — Real-time integrations
- [ ] MQTT adapter with authentication and topic allowlists
- [ ] Backpressure, retries, idempotency and dead-letter handling
- [ ] Streaming persistence and replay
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
- [ ] Deployment runbooks, backups and disaster recovery
- [ ] Pilot acceptance criteria and operational support model

## Stage 6 — Multi-industry expansion
- [ ] Domain adapter interface and industry-specific schemas
- [ ] Validate one additional asset-heavy domain at a time
- [ ] Preserve tenant-specific models and data boundaries
- [ ] Re-run domain-shift and safety validation for each domain

A checklist item is complete only after implementation and verification. Future stages are not represented as shipped.
