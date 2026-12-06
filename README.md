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
pip install -e ".[dev]"
# PowerShell: $env:AINUS_ENV="demo"
# Windows cmd: set AINUS_ENV=demo
# macOS/Linux: export AINUS_ENV=demo
uvicorn ainus.api:app --reload
```

Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs. The SQLite database is created at `data/ainus.sqlite3`; override it with `AINUS_DATABASE_PATH`.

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
