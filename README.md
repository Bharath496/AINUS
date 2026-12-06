# AINUS — Adaptive Industrial Intelligence Platform

AINUS is a research-oriented platform for asset-aware operational risk intelligence. It combines machine learning, optional deep learning, operational context and human feedback to help industrial teams investigate equipment anomalies and prioritize maintenance.

> **Safety boundary:** AINUS is decision support, not a safety controller. It must never control industrial equipment. Predictions are estimates, not guarantees. A qualified person must verify every intervention.

## Current implementation

- FastAPI service and browser dashboard with role-specific operator, technician, maintenance-manager and plant-manager views.
- Synthetic event stream and ML demo baseline (Isolation Forest + Random Forest).
- Versioned canonical sensor event schema v1.0 with source, site, asset, timestamps, quality and extensible named measurements.
- CSV event ingestion with strict validation, row-level error reporting, single-organization batch enforcement and idempotent event IDs.
- Durable SQLite event storage with migrations, indexes, atomic batch writes and Docker named-volume persistence.
- Reproducible labelled-data benchmark using asset-held-out splits, a majority-class baseline, Random Forest metrics, dataset checksum and experiment report.
- Optional PyTorch LSTM autoencoder experiment, tests, Docker and CI.

The simulator and generated benchmark data are **synthetic**. They are software smoke tests, not evidence of industrial model accuracy.

## Run locally (Python 3.11+)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,cloud]"
# PowerShell: $env:AINUS_ENV="demo"
# Windows cmd: set AINUS_ENV=demo
# macOS/Linux: export AINUS_ENV=demo
uvicorn ainus.api:app --reload
```

Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs. The SQLite database is created at `data/ainus.sqlite3`; override it with `AINUS_DATABASE_PATH`. Optional Neon/PostgreSQL replication uses `AINUS_CLOUD_DATABASE_URL`; keep this secret out of Git and frontend code.

Run tests and the synthetic benchmark:

```bash
pytest
python -m ainus.ml.generate_benchmark_data --output data/synthetic_benchmark.csv --seed 42
python -m ainus.ml.benchmark --csv data/synthetic_benchmark.csv --output artifacts/benchmark --seed 42 --dataset-source "AINUS synthetic generator" --dataset-license "MIT project-generated demo data" --label-provenance "synthetic rule labels"
```

Optional DL experiment: `pip install -e ".[deep-learning]" && python -m ainus.dl.train`.

## Data ingestion

The canonical event contract and strict CSV format are documented in [DATA_FOUNDATION.md](docs/DATA_FOUNDATION.md). Example file: [examples/canonical_sensor_events.csv](examples/canonical_sensor_events.csv).

Import the example into a running local demo:

```bash
curl --data-binary @examples/canonical_sensor_events.csv \
  -H "Content-Type: text/csv" \
  "http://127.0.0.1:8000/api/ingest/csv?filename=canonical_sensor_events.csv"
```

The importer accepts one organization per batch, validates all rows before writing, commits accepted rows atomically, and treats repeated organization/event IDs as duplicates. The raw-body limit defaults to 10 MiB (`AINUS_MAX_CSV_BYTES`).

## API

- `GET /api/health`
- `GET /api/assets`
- `POST /api/predict`
- `GET /api/events` — synthetic Server-Sent Events stream
- `POST /api/events/ingest` — canonical event persistence
- `POST /api/ingest/csv` — CSV batch ingestion
- `GET /api/storage/stats`
- `POST /api/feedback`
- `GET /api/feedback/summary`

Example `POST /api/events/ingest`:

```json
{
  "schema_version": "1.0",
  "event_id": "evt-0001",
  "organization_id": "demo-factory",
  "site_id": "site-a",
  "asset_id": "motor-01",
  "source_id": "gateway-01",
  "source_protocol": "opcua",
  "observed_at": "2026-01-01T10:00:00Z",
  "measurements": {
    "temperature_c": {"value": 68.2, "unit": "Cel", "quality": "good"},
    "vibration_mm_s": {"value": 0.31, "unit": "mm/s", "quality": "good"}
  }
}
```

## Storage and security boundary

Sensor events are persisted in SQLite, configured by `AINUS_DATABASE_PATH` (default `data/ainus.sqlite3`). Docker Compose uses a named volume. Current rolling asset profiles and feedback remain in process memory. SQLite is a local single-node foundation; it is not the final production multi-tenant database.

Ingestion endpoints are deliberately enabled only when `AINUS_ENV=demo`. The application defaults to `AINUS_ENV=production` (fail closed); Docker Compose explicitly selects demo mode for local use. Authentication, authorization, server-side tenant resolution, encrypted production storage, retention/deletion policies and production deployment controls are not implemented. **Do not expose demo ingestion endpoints publicly or submit confidential real-plant data.** See [DATA_FOUNDATION.md](docs/DATA_FOUNDATION.md) and [SECURITY.md](docs/SECURITY.md).

## Research and documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Data foundation: schema, CSV, SQLite and benchmark](docs/DATA_FOUNDATION.md)
- [Research and validation protocol](docs/RESEARCH.md)
- [Industrial integration boundary](docs/INTEGRATION.md)
- [Delivery roadmap](docs/ROADMAP.md)
- [Security and safety](docs/SECURITY.md)

No synthetic benchmark score is presented as industrial performance. Real-data validation, authenticated multi-tenant deployment, production monitoring and independent industrial evaluation remain outstanding.

## License

MIT. See [LICENSE](LICENSE).


## Hybrid local + cloud storage

AINUS uses SQLite as its local edge-first write store and PostgreSQL (Neon-compatible) as an idempotent cloud replica. The local database remains usable when the network is down. A retryable outbox tracks unsynced rows; the cloud copy uses the same `(organization_id, event_id)` uniqueness key. The cloud replica is considered synchronized only after the cloud transaction commits and the local outbox is marked. A crash between those steps is safe: the next sync replays the event and PostgreSQL ignores the duplicate.

1. Create a free Neon PostgreSQL project at https://neon.com/ and copy its pooled connection string.
2. Copy `.env.example` to `.env` and set `AINUS_CLOUD_DATABASE_URL` to that string. The `.env` file is git-ignored. Never paste the real connection string into source code or commit it. It must include `sslmode=require` or stronger. Keep the secret out of Git and frontend code.
3. Install cloud support with `pip install -e ".[cloud]"`.
4. Run `python -m ainus.sync` to replicate pending local events. Schedule this command periodically when the app is online.
5. Check `GET /api/storage/stats` for pending, synced and failed counts.

The current Neon Free plan is suitable for development and a small pilot, not a production durability guarantee: it includes 1 GB per project, 100 compute-hours per month, a five-minute idle scale-to-zero policy and a six-hour restore history. Free-tier limits can suspend compute or block writes. Maintain independent local backups and test restore procedures. A Neon account and database are not provisioned automatically; the account owner must create the project and supply its connection secret.

For Docker Compose, export `AINUS_CLOUD_DATABASE_URL` before `docker compose up`. SQLite remains in the Docker named volume when cloud credentials are absent.

Create a consistent local SQLite snapshot with an integrity check and SHA-256 manifest:

```bash
python -m ainus.backup --output-dir backups/local --keep 14
```

Create and verify an independent local archive of the cloud PostgreSQL database (requires PostgreSQL client tools `pg_dump` and `pg_restore`, and `AINUS_CLOUD_BACKUP_DATABASE_URL` set to the direct, non-pooler Neon connection string). Keep `AINUS_CLOUD_DATABASE_URL` as the pooled connection string for application sync:

```bash
python -m ainus.cloud_backup --output-dir backups/cloud --keep 14
```

The two backup commands are manual/schedulable utilities, not background services. Schedule them on a machine that remains available, copy backups to a second independent location, protect the files with OS disk encryption, and perform periodic restore drills. A backup file on the same device is not a disaster-recovery copy.

## MQTT edge connector

A separately runnable TLS MQTT subscriber is available for controlled demo integration. Install `pip install -e ".[mqtt]"`, configure the broker URL, unique client ID and per-client username/password in the ignored `.env` file, set `AINUS_ENV=demo`, then run:

```bash
python -m ainus.mqtt_ingest
```

It subscribes to the fixed AINUS event topic, validates that topic identity matches the canonical payload, and persists locally before acknowledging QoS 1 messages. Invalid messages are written to a durable dead-letter audit table without storing their raw payload. Live broker authentication, ACLs, reconnect behavior and OT network approval still require testing with a site-approved broker. This is not a production PLC/SCADA connection.

## Stored-event inference

After canonical events are imported, infer directly from a stored event:

```bash
curl -X POST "http://127.0.0.1:8000/api/events/evt-0001/predict?organization_id=demo-factory&user_role=technician"
```

The adapter requires all five model channels to be present and good quality. It performs explicit, tested conversions (for example Kelvin to Celsius and kPa to bar); unknown units are rejected rather than guessed. This endpoint remains demo-only until authenticated tenant authorization is implemented.
