# AINUS delivery roadmap

AINUS is delivered in verifiable stages. A checkbox means the code exists and has automated coverage where practical; it does not imply industrial validation or production approval.

## Stage 0 — Reproducible MVP baseline
- [x] FastAPI service and browser dashboard
- [x] Synthetic sensor event stream
- [x] ML anomaly and fault baseline
- [x] Per-asset rolling baseline and contextual recommendations
- [x] Human-review boundary and feedback capture without automatic relabelling
- [x] Optional LSTM autoencoder research module
- [x] Tests, Docker and CI

## Stage 1 — Data foundation and evaluation
- [x] Canonical sensor event schema v1.0 with source, tenant/site/asset identity, UTC timestamps and quality
- [x] SQLite durable event storage, migrations, idempotency, indexes and atomic batch persistence
- [x] Durable human feedback capture with explicit no-auto-training-label boundary
- [x] Strict CSV ingestion with row validation and duplicate detection
- [x] Reproducible asset-held-out synthetic benchmark and dataset provenance report
- [x] PostgreSQL cloud replica adapter and retryable SQLite outbox sync (requires a user-provisioned database)
- [x] Local SQLite backup utility with integrity check and checksum manifest
- [x] Cloud PostgreSQL archive utility with verification and retention (requires PostgreSQL client tools)
- [ ] Production-grade tenant isolation, cloud migrations and managed database operations
- [ ] Repeated group cross-validation, temporal holdout and model/data registry

## Stage 2 — Ingestion and operational observability
- [x] TLS MQTT subscriber with fixed topic allowlist, payload bounds, QoS 1 manual acknowledgement and durable rejection audit (live broker not yet verified)
- [x] Stored canonical-event to unit-aware ML inference adapter
- [x] Durable inference history keyed by organization, event and model version
- [x] Retryable cloud replication for inference history
- [x] Idempotent stored-event inference API
- [x] Bounded replay API for events without an inference result
- [x] Source freshness summary based on locally received events
- [ ] Heartbeat-aware source health, queue backpressure and retry orchestration
- [ ] Alert lifecycle: delivery, acknowledgement, escalation and closure
- [ ] Configurable source mappings and richer data-quality diagnostics

## Stage 3 — Research-grade intelligence
- [ ] Train and evaluate on licensed, documented industrial datasets
- [ ] Calibrate risk and uncertainty on held-out assets
- [ ] Compare global, per-asset and transfer-learning approaches
- [ ] Evaluate multimodal vibration and acoustic features
- [ ] Explainability, drift detection and model monitoring
- [ ] Independent validation with industrial partner data

## Stage 4 — Organization-ready product
- [ ] Authentication, authorization, RBAC and server-enforced tenant isolation
- [ ] Asset registry, maintenance plans, work orders and spare-parts context
- [ ] Retrieval over approved equipment manuals and maintenance history
- [ ] Role-aware explanations and recommendation workflow
- [ ] Persistent feedback, audit, privacy, retention and export controls
- [ ] Site, line and fleet-level operational dashboards

## Stage 5 — Production readiness
- [ ] Threat model and independent security review
- [ ] Load, failure-recovery and resilience testing
- [ ] Model monitoring, rollback and human override
- [ ] Scheduled off-device backups and verified restore drills
- [ ] Deployment runbooks, incident response and support model
- [ ] Pilot acceptance criteria, safety review and operational sign-off

## Stage 6 — Unified four-domain intelligence\n- [x] Shared entity profiles for individuals, learners, assets and organizations (experimental demo)\n- [x] Idempotent behavioural observation store with organization/entity/domain scoping\n- [x] Personalized robust-baseline anomaly scoring with minimum-history safeguards\n- [x] Initial adaptive learner-mastery heuristic and next-step guidance\n- [ ] Consent, authenticated identity, tenant isolation and user-controlled data lifecycle\n- [ ] Validated personalized recommendation engine with feedback and outcome evaluation\n- [ ] Early-risk models calibrated against domain-specific, real-world outcomes\n- [ ] Adaptive learning policy validated with educators and learner outcome data\n- [ ] Cross-domain model registry, feature governance and privacy-preserving evaluation\n\n## Stage 7 — Multi-industry expansion
- [ ] Stable domain-adapter interface and industry-specific schemas
- [ ] Validate one additional asset-heavy domain at a time
- [ ] Preserve tenant-specific model and data boundaries
- [ ] Re-run domain-shift and safety validation for each domain

## Completion definition

AINUS is not complete merely because the dashboard runs. A production-capable release requires validated real-world data, calibrated models, secure tenant boundaries, persistent audit and feedback, monitored integrations, recovery drills, documented operating procedures and independent acceptance by an industrial partner.

AINUS remains advisory-only. It must never directly actuate equipment or replace a qualified maintenance or safety decision.
