# AINUS — Unified Personalized Intelligence Platform

AINUS is a research-oriented, multi-domain intelligence platform. One shared foundation supports four connected capabilities: personalized intelligence, early risk detection and prevention, adaptive learning intelligence, and personalized anomaly detection. It combines entity-specific profiles, behavioural histories, machine learning, optional deep learning, context and human feedback. Industrial asset intelligence is the first implemented domain; personal and learning capabilities are being built on the same shared platform.

> **Safety boundary:** AINUS is decision support, not a safety controller. It must never control industrial equipment. Predictions are estimates, not guarantees. A qualified person must verify every intervention.

## Current implementation

- FastAPI service and browser dashboard with role-specific operator, technician, maintenance-manager and plant-manager views.\n- Shared multi-domain intelligence foundation: organization-scoped profiles for individuals, learners, assets and organizations; idempotent behavioural observations; entity-specific robust baselines; and a first adaptive learner-mastery heuristic.
- Synthetic event stream and ML demo baseline (Isolation Forest + Random Forest).
- Versioned canonical sensor event schema v1.0 with source, site, asset, timestamps, quality and extensible named measurements.
- Strict CSV ingestion with row-level error reporting, single-organization batch enforcement and idempotent event IDs.
- Local SQLite storage with WAL, full synchronous commits, migrations, indexes, atomic writes and Docker named-volume persistence.
- Optional Neon-compatible PostgreSQL cloud replica with retryable outbox sync for sensor events and model-versioned inference history.
- Verified local SQLite and cloud PostgreSQL backup utilities.
- Unit-aware inference from stored canonical events, durable model-versioned inference history, idempotent re-requests and bounded replay for previously unprocessed events.
- Source freshness summaries to identify data sources that have stopped reporting or are delivering poor-quality events.
- Optional TLS MQTT subscriber with topic/payload identity checks, QoS 1 manual acknowledgement and durable rejection audit.
- Reproducible asset-held-out benchmark, optional PyTorch LSTM autoencoder experiment, tests, Docker and CI.

The simulator and generated benchmark data are **synthetic**. They are software smoke tests, not evidence of industrial model accuracy. The cloud replica and MQTT connector are implemented but require user-provisioned accounts/broker credentials before live connectivity can be tested.

## Quick start

Python 3.11+:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,cloud]"
# Copy .env.example to .env and set AINUS_ENV=demo.
uvicorn ainus.api:app --reload
```

Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs. The SQLite database is created at `data/ainus.sqlite3`; override it with `AINUS_DATABASE_PATH`. The ignored `.env` file is loaded automatically; shell environment variables take precedence.

Run tests and the synthetic benchmark:

```bash
pytest
python -m ainus.ml.generate_benchmark_data --output data/synthetic_benchmark.csv --seed 42
python -m ainus.ml.benchmark --csv data/synthetic_benchmark.csv --output artifacts/benchmark --seed 42 --dataset-source "AINUS synthetic generator" --dataset-license "MIT project-generated demo data" --label-provenance "synthetic rule labels"
```

Optional DL experiment: `pip install -e ".[deep-learning]" && python -m ainus.dl.train`.

## Shared four-domain intelligence (experimental)

The dashboard includes an interactive synthetic lab for personalized behaviour, early-risk screening, adaptive learning and personalized anomaly detection. It uses fixed synthetic identities and values only; do not enter real personal, health or student data.

The `/api/intelligence` API supports organization-scoped profiles, behaviour observations, personalized anomaly assessments, early-risk trend screening, explainable recommendations, persistent human feedback, learner mastery estimates and prerequisite-aware learning paths. Use `POST /api/intelligence/assess` to record an observation and receive a baseline assessment, risk screen and recommendation set. Use `POST /api/intelligence/learning/path` with an educator-defined prerequisite graph to build a learner-specific path. Feedback is a review signal, never silently treated as ground truth. Assessment outputs are stored with observation IDs and reasoning-engine versions; retrieve them through `GET /api/intelligence/recommendations/history/{entity_type}/{entity_id}?organization_id=...`. A tenant-scoped typed relationship graph connects individuals, learners, assets and organizations through explicit relations such as maintains, studies, depends_on and mitigates. Use `POST /api/intelligence/graph/edges` and `GET /api/intelligence/graph/neighborhood/{entity_type}/{entity_id}?organization_id=...` to manage bounded relationships. The summary endpoint also reports graph link counts.

Personal and learner observations require a versioned, purpose-specific consent receipt (`POST /api/intelligence/consent`); the latest receipt controls processing, so a later withdrawal blocks new assessments. Data lifecycle endpoints provide local export and deletion for an entity. They are demo-only and do not automatically erase cloud replicas or backups. Authentication, verified tenant resolution and consent enforcement remain required before real personal or learner data can be processed.

## Data ingestion

The canonical event contract and strict CSV format are documented in [DATA_FOUNDATION.md](docs/DATA_FOUNDATION.md). Example file: [examples/canonical_sensor_events.csv](examples/canonical_sensor_events.csv).

Import the example into a running local demo:

```bash
curl --data-binary @examples/canonical_sensor_events.csv \\
  -H "Content-Type: text/csv" \\
  "http://127.0.0.1:8000/api/ingest/csv?filename=canonical_sensor_events.csv"
```

The importer accepts one organization per batch, validates rows before writing, commits accepted rows atomically, and treats repeated organization/event IDs as duplicates. The raw-body limit defaults to 10 MiB (`AINUS_MAX_CSV_BYTES`).

## Hybrid local + cloud storage

AINUS uses SQLite as its local edge-first write store and PostgreSQL as an idempotent cloud replica. Local ingestion continues when the network is unavailable. Durable outboxes track unsynced events and inference runs; cloud writes are idempotent on `(organization_id, event_id)` for events and `(organization_id, event_id, model_version)` for inference history. The local rows are marked synced only after the cloud transaction commits. A crash between those steps is safe: retrying is idempotent.

1. Create a free Neon PostgreSQL project at https://neon.com/ and copy its **pooled** connection string.
2. Copy `.env.example` to `.env` and set `AINUS_CLOUD_DATABASE_URL` to that pooled URL with `sslmode=require` or stronger. Never commit or share the secret.
3. Run `python -m ainus.sync` to replicate pending local events. Schedule this command periodically when the application is online.
4. Check `GET /api/storage/stats` for pending, synced and failed counts.

The Neon Free plan currently lists 1 GB per project, 100 compute-hours per month, 5 GB monthly network transfer, a five-minute idle scale-to-zero policy and a six-hour instant-restore history. It is suitable for development and small pilots, not a production backup SLA. Quota exhaustion can suspend compute or block writes. The Neon account and database are **not provisioned automatically**; the account owner must create the project and supply its connection secret.

For Docker Compose, export `AINUS_CLOUD_DATABASE_URL` before `docker compose up`. SQLite remains in the Docker named volume when cloud credentials are absent.

### Backups

Create a consistent local SQLite snapshot with an integrity check and SHA-256 manifest:

```bash
python -m ainus.backup --output-dir backups/local --keep 14
```

Create and verify a local archive of the cloud PostgreSQL database. This requires PostgreSQL client tools (`pg_dump` and `pg_restore`) and `AINUS_CLOUD_BACKUP_DATABASE_URL` set to the **direct, non-pooler** Neon connection string. Keep `AINUS_CLOUD_DATABASE_URL` as the pooled URL for application sync:

```bash
python -m ainus.cloud_backup --output-dir backups/cloud --keep 14
```

These are manual/schedulable utilities, not background services. Schedule them on an available machine, copy backups to a second independent location, protect files with OS disk encryption and perform restore drills. A backup on the same device is not disaster recovery.

## MQTT edge connector

A separately runnable TLS MQTT subscriber is available for controlled demo integration. Install `pip install -e ".[mqtt]"`, configure the broker URL, unique client ID and per-client username/password in `.env`, set `AINUS_ENV=demo`, then run:

```bash
python -m ainus.mqtt_ingest
```

It subscribes to a fixed AINUS event topic, validates topic identity against the canonical payload, and persists locally before acknowledging QoS 1 messages. Invalid messages are written to a durable dead-letter audit table without storing their raw payload. Live broker authentication, ACLs, reconnect behavior and OT network approval still require testing with a site-approved broker. This is not a production PLC/SCADA connection.

## Stored-event inference

After canonical events are imported, infer directly from a stored event:

```bash
curl -X POST "http://127.0.0.1:8000/api/events/evt-0001/predict?organization_id=demo-factory&user_role=technician"
```

The adapter requires all five model channels to be present and good quality. It performs explicit, tested conversions (for example Kelvin to Celsius and kPa to bar); unknown units are rejected instead of guessed. This endpoint remains demo-only until authenticated tenant authorization is implemented.

## API

- `GET /api/health`
- `GET /api/assets`
- `POST /api/predict`
- `GET /api/events` — synthetic Server-Sent Events stream
- `POST /api/events/ingest` — canonical event persistence
- `POST /api/ingest/csv` — CSV batch ingestion
- `GET /api/storage/stats` — local event/inference sync, feedback counts and MQTT rejection counts
- `GET /api/sources/health?organization_id=demo-factory` — source freshness and quality summary
- `GET /api/inference/history?organization_id=demo-factory` — persisted inference history
- `POST /api/inference/replay?organization_id=demo-factory&limit=100` — process a bounded batch of stored events without a result
- `POST /api/events/{event_id}/predict` — infer from a stored canonical event
- `POST /api/feedback`
- `GET /api/feedback/summary` — persisted human feedback, not training labels

## Security and production boundary

The application defaults to `AINUS_ENV=production` (fail closed); Docker Compose explicitly selects demo mode for local use. Outside demo mode, API routes require an OIDC bearer token configured with `AINUS_OIDC_ISSUER`, `AINUS_OIDC_AUDIENCE` and `AINUS_OIDC_JWKS_URL`. The middleware verifies JWT signature, issuer, audience, expiry, subject and an organization claim, then rejects query/body organization IDs that do not match the verified tenant. CSV import and the synthetic server-sent event stream remain demo-only. This is an authentication and tenant-scope foundation, not complete production authorization: resource-level ownership checks, browser login/session integration, database-level row security, consent-management UI, independent security review and managed key rotation remain outstanding. Route-level role gates currently recognize `platform_admin`, `org_admin`, `operator`, `technician`, `educator` and `guardian` roles. **Do not expose demo ingestion endpoints publicly or submit confidential real-plant data.**

Current rolling asset profiles remain in process memory. Human feedback is persisted in local SQLite but is not replicated to the cloud yet. The cloud replica stores canonical sensor events and model-versioned inference history; import-batch audit metadata, feedback, user profiles and model artifacts are not replicated. Cloud sync is a manually scheduled command, not a continuous daemon. See [SECURITY.md](docs/SECURITY.md).

## Research and documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Data foundation and storage](docs/DATA_FOUNDATION.md)
- [Research and validation protocol](docs/RESEARCH.md)
- [Industrial integration boundary](docs/INTEGRATION.md)
- [Delivery roadmap](docs/ROADMAP.md)
- [Security and safety](docs/SECURITY.md)

No synthetic benchmark score is presented as industrial performance. Real-data validation, authenticated multi-tenant deployment, continuous replication, scheduled off-device backups, production monitoring and independent industrial evaluation remain outstanding.

## License

MIT. See [LICENSE](LICENSE).
