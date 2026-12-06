# AINUS architecture

## Product boundary

AINUS is a human-reviewed decision-support platform. It must not connect to PLC/SCADA write paths, safety systems or actuators. The current live dashboard stream is synthetic; the canonical event ingestion API is a separate data path.

## Logical components

1. **Source adapters:** synthetic generator and controlled CSV ingestion today; future approved MQTT, OPC UA and vendor adapters.
2. **Canonical contract:** versioned `CanonicalSensorEvent` v1.0 with organization/site/asset identity, source provenance, UTC timestamps, sequence, quality and extensible named measurements.
3. **Validation and ingestion:** strict Pydantic validation, timezone checks, finite numeric values, explicit missing-quality values, single-organization CSV batch enforcement and idempotent event keys.
4. **Persistence:** SQLite event store with versioned migration, transactional batch insert, organization/event uniqueness and asset/site time indexes.
5. **Feature adapter:** maps only known, good-quality channels to the five-feature demo ML model. It does not fabricate missing values or perform arbitrary unit conversion.
6. **ML:** Isolation Forest anomaly score and Random Forest fault-classification baseline, trained on synthetic demo data.
7. **Research benchmark:** labelled CSV, asset-held-out group split, fixed seed, majority-class baseline, Random Forest metrics, dataset checksum and report.
8. **Inference history:** durable, model-versioned results keyed by organization and source event; duplicate requests reuse the stored result. Role-specific recommendations are rendered for the requesting role.
9. **Replay and source observability:** bounded replay finds stored events without a result; source freshness summaries are derived from receive timestamps and event quality.
10. **Decision layer:** transparent risk fusion and role-aware action templates.
11. **Human feedback:** outcomes are recorded separately and are not automatically treated as training labels.
12. **Unified intelligence layer:** organization-scoped entity profiles, behavioural observations, per-entity robust baselines and adaptive learner-mastery estimates.\n13. **Presentation:** FastAPI API and browser dashboard, including local CSV import controls.

## Unified intelligence and reasoning

The four-domain core shares profiles, event history, entity-specific baselines, evidence-linked recommendations, feedback provenance and adaptive learning-path planning. `ainus/reasoning.py` returns explainable recommendation candidates. `ainus/risk.py` performs a transparent longitudinal trend screen with minimum-history safeguards; it is not a calibrated event probability. `ainus/learning.py` plans over an educator-provided prerequisite graph and heuristic learner mastery. The dashboard reads the shared intelligence summary API.

## Unified intelligence, provenance and privacy

The shared intelligence foundation supports individual, learner, asset and organization entities. Typed relationships are stored in `ainus/knowledge_graph.py` with organization-scoped uniqueness and bounded neighborhood queries; they are not an unrestricted graph database. `ainus/reasoning.py` emits evidence-linked recommendation candidates. `ainus/risk.py` performs versioned statistical trend screening and non-causal counterfactual scenarios. `ainus/learning.py` plans over educator-supplied prerequisite graphs and heuristic learner mastery.

Recommendation outputs are persisted by observation ID and reasoning-engine version in `ainus/recommendation_store.py`. Reviewer feedback is stored separately and is never automatically promoted to a ground-truth label. Purpose-specific consent receipts gate personal and learner profile/observation/learning operations in demo mode. Entity export and deletion cover local profiles, observations, feedback, consent receipts, graph links and recommendation history; cloud replicas and backup archives still require separately managed retention/deletion procedures.

All these APIs remain demo-only until verified authentication, server-derived tenant identity, authorization, audit and cloud lifecycle enforcement are completed. Caller-supplied organization IDs are not a production authorization mechanism.

## Data boundaries

The canonical event store is durable. Rolling asset profiles remain in process memory. Human feedback is persisted in local SQLite but is not yet replicated to cloud PostgreSQL. Inference history is persisted locally in SQLite but is not yet replicated to the cloud PostgreSQL store. Source health is an event-freshness estimate, not a heartbeat-aware monitoring system. The SQLite database is intended for local development and single-node evaluation; it is not production multi-tenant infrastructure. Ingestion endpoints are demo-mode only until authentication, server-side tenant resolution, authorization, retention and audit controls are implemented.

## Production evolution

Move the storage interface to PostgreSQL and evaluate TimescaleDB for higher-volume time-series workloads when concurrency, multi-instance deployment and retention needs justify it. Add authenticated organization resolution, schema migration discipline, backups/restore tests, data lifecycle controls, ingestion observability, model/data lineage, repeated asset-held-out evaluation and independent industrial validation before production use.
