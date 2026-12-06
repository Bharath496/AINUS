# AINUS event data foundation

## 1. Canonical sensor event v1.0

The source-neutral contract is implemented in `ainus/event_schema.py`. One event represents one asset observation at one source timestamp and can carry multiple named measurements.

Required identity and provenance:
- `event_id`: stable source event identifier; unique within an organization.
- `organization_id`, `site_id`, `asset_id`: ownership and asset hierarchy.
- `source_id`, `source_protocol`, optional `source_event_id`: ingestion provenance.
- `observed_at`: source timestamp with explicit timezone/UTC offset; normalized to UTC.
- `received_at`: ingestion timestamp.
- `schema_version`: currently `1.0`.
- `sequence_number`: optional source sequence.
- `quality`: good, uncertain, bad, stale or missing.

Each measurement has a numeric finite value, unit, optional sensor ID and its own quality flag. Measurements are a dictionary keyed by stable channel names, not a fixed set of five columns. Operating context and bounded scalar metadata are separate from sensor measurements.

Example:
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
  "sequence_number": 42,
  "quality": "good",
  "measurements": {
    "temperature_c": {"value": 68.2, "unit": "Cel", "sensor_id": "temp-01", "quality": "good"},
    "vibration_mm_s": {"value": 0.31, "unit": "mm/s", "sensor_id": "vib-01", "quality": "good"}
  },
  "operating_context": {"load_pct": 72.0, "mode": "production"}
}
```

The canonical event is deliberately wider than the current model. The existing demo model adapter recognizes temperature, vibration, pressure, current and operating-hours channels. Missing channels are not fabricated. Unit conversion and per-machine feature mapping must be explicitly configured before using other source datasets for model inference.

## 2. CSV ingestion

The first importer accepts one event per row with a `measurements_json` cell containing the JSON object shown above. Required columns:

`event_id, organization_id, site_id, asset_id, source_id, observed_at, measurements_json`

Optional columns: `source_protocol, source_event_id, sequence_number, quality`.

A CSV batch must contain exactly one organization. Rows are parsed and validated before persistence; mixed-organization batches are rejected before any event is written. Valid rows are committed in one SQLite transaction. Repeated `(organization_id, event_id)` pairs are idempotent and counted as duplicates. Invalid rows are returned with line numbers; the importer does not silently coerce malformed readings to zero.

The demo API accepts a raw UTF-8 CSV request body:

```bash
curl --data-binary @examples/canonical_sensor_events.csv \
  -H "Content-Type: text/csv" \
  "http://127.0.0.1:8000/api/ingest/csv?filename=canonical_sensor_events.csv"
```

The upload is limited by `AINUS_MAX_CSV_BYTES` (default 10 MiB). The current endpoint is intentionally enabled only when `AINUS_ENV=demo`; the application defaults to `AINUS_ENV=production` and fails closed because authentication and tenant authorization are not yet implemented. Do not expose it to the public internet or upload confidential plant data.

## 3. Durable storage

The first durable backend is SQLite using Python's standard library. Database path is configured with `AINUS_DATABASE_PATH`, default `data/ainus.sqlite3`. It has:
- versioned schema migrations;
- sensor event records with the complete canonical JSON payload;
- uniqueness on `(organization_id, event_id)`;
- indexes for organization/asset/time and organization/site/time;
- CSV import-batch accounting;
- transactional batch writes and restart persistence.

Docker Compose mounts a named volume at `/app/data`, so the SQLite database survives container replacement. Back up the volume and test restores before relying on it.

SQLite is the local edge store; PostgreSQL is the optional cloud replica. Before production, add authenticated organization resolution, row-level tenant authorization, independent scheduled backups, retention/deletion policies and tested disaster recovery. Add authenticated organization resolution, row-level tenant authorization, encryption, retention/deletion policies, backup/restore and audit controls before real plant data is accepted. Caller-supplied organization IDs are identifiers, not proof of authorization.

## 4. Hybrid local and cloud storage

SQLite remains the local edge-first write store. Migration v2 adds a durable cloud-sync outbox (sync timestamp, retry count and last error). `ainus/cloud_storage.py` provides a PostgreSQL replica; `ainus/sync.py` uploads batches with a stable organization/event uniqueness key. Cloud writes use `ON CONFLICT DO NOTHING`, and local rows are marked synced only after the cloud transaction commits. If the process stops after the cloud commit but before the local acknowledgement, retrying is safe and does not duplicate cloud rows. Network errors leave local events pending and record the failure.

Neon is the selected zero-cost hosted PostgreSQL option for development. Current Free plan documentation lists 1 GB per project, 100 compute-hours per month, 5 GB network transfer per month, scale-to-zero after five idle minutes and a six-hour instant-restore history. The Free plan is not a production backup SLA. It can suspend compute when quota is exhausted. Keep local backups, export cloud backups independently and rehearse restores before relying on the replica. See the [Neon Free plan limits](https://neon.com/docs/introduction/plans) and [connection pooling guide](https://neon.com/docs/connect/connection-pooling).

Set `AINUS_CLOUD_DATABASE_URL` to the pooled Neon connection string with `sslmode=require`. Set `AINUS_CLOUD_BACKUP_DATABASE_URL` separately to the direct (non-pooler) connection string for `pg_dump` backups. Install `pip install -e ".[cloud]"`, then run `python -m ainus.sync`. Never commit credentials. The cloud project must first be created by the account owner and its connection secret supplied. `GET /api/storage/stats` reports local outbox counts; it does not imply cloud connectivity unless configured and synchronized.

Run `python -m ainus.backup --output-dir backups/local --keep 14` for a consistent local SQLite snapshot with an integrity check and SHA-256 manifest. Run `python -m ainus.cloud_backup --output-dir backups/cloud --keep 14` for a verified custom-format `pg_dump` of the cloud database; this requires PostgreSQL client tools and the direct (non-pooler) Neon connection string. These are manual commands that can be scheduled with the host operating system. Keep copies on a second independent device or storage service and test restoration. A local backup stored only on the same computer does not protect against loss of that computer.

The cloud replica contains canonical events and model-versioned inference results. Import-batch audit metadata, locally persisted feedback, user profiles and model artifacts are not replicated yet. This is an explicit scope boundary.

## 5. Reproducible benchmark

The labelled benchmark pipeline is `ainus/ml/benchmark.py`. Its input is the same canonical event CSV format used by ingestion, with one additional `fault_label` column. This keeps source identity, site/asset identity, timestamps, quality and measurements consistent between stored observations and benchmark records.

The label column must contain binary values `0` (healthy) or `1` (fault), with label provenance documented. The benchmark requires all five demo channels to be present and good quality: temperature, vibration, pressure, current and operating hours. It requires one consistent unit per feature across the dataset. It does not silently convert units; mixed units are rejected.

The split uses scikit-learn `GroupShuffleSplit` grouped by `site_id/asset_id`; all rows from a held-out asset stay out of training. A fixed random seed, feature units, dataset SHA-256, code revision, environment versions, model parameters, train/test asset groups and metrics are written to `benchmark_report.json`. A majority-class baseline is reported beside the Random Forest model. Metrics include precision, recall, F1, PR-AUC, ROC-AUC and the confusion matrix. Incomplete or non-good-quality events are excluded and counted in the report.

Generate an explicitly synthetic smoke-test dataset and run the benchmark:

```bash
python -m ainus.ml.generate_benchmark_data --output data/synthetic_benchmark.csv --seed 42
python -m ainus.ml.benchmark --csv data/synthetic_benchmark.csv --output artifacts/benchmark --seed 42 --dataset-source "AINUS synthetic generator" --dataset-license "MIT project-generated demo data" --label-provenance "synthetic rule labels"
```

Synthetic smoke-test scores are only a software test. They are not industrial evidence. For real experiments, record the dataset licence, version, checksum, sensor units, asset identity, label provenance and maintenance-event definition. Keep assets separated; do not randomly split overlapping windows from the same physical machine across train and test. Tune thresholds on validation data and keep a final untouched holdout.

## 6. Research and implementation references

- Pandera's documentation describes explicit dataframe schema and data-level validation for scientific and production data pipelines: https://pandera.readthedocs.io/en/stable/
- DuckDB documents explicit CSV and Parquet ingestion paths; it remains an option for offline analytics, not the transactional event store in this implementation: https://duckdb.org/docs/current/clients/python/data_ingestion
- scikit-learn documents `GroupShuffleSplit` as a group-aware split, with group identity kept together and a fixed `random_state` for reproducibility: https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupShuffleSplit.html
- OPC UA and MQTT integration design is covered in [INTEGRATION.md](INTEGRATION.md).

## 7. Current limitations

- SQLite is single-node local persistence, not multi-tenant production storage.
- The PostgreSQL replica stores canonical sensor events and model-versioned inference history; CSV import-batch audit metadata, locally persisted feedback, profiles and model artifacts are not replicated.
- Cloud sync is a manually scheduled command, not a continuously running daemon.
- Neon Free does not provide a production backup SLA; separate backup scheduling and restore drills remain operational responsibilities.
- API ingestion is demo-mode only and has no authentication or authorization.
- The CSV format is strict and currently expects JSON measurements per row; source-specific CSV mapping is future work.
- The canonical event contract currently supports v1.0; future event-schema versions need explicit compatibility migrations.
- The benchmark is a single deterministic group holdout, not repeated nested cross-validation or a prospective industrial trial.
- The current ML feature adapter is limited to five demo channels and converts only an explicit allowlist of units; unsupported units are rejected. Benchmark input adds a separate binary label field to the canonical event CSV; labels are not part of production sensor events.
