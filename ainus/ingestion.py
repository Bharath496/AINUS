"""Strict CSV ingestion into the canonical event contract."""
import csv
import io
import json
from datetime import datetime
from uuid import uuid4

from pydantic import ValidationError

from .event_schema import CanonicalSensorEvent, SensorMeasurement
from .storage import EventStore

REQUIRED_COLUMNS = {
    "event_id", "organization_id", "site_id", "asset_id", "source_id",
    "observed_at", "measurements_json",
}


def import_csv_text(text: str, store: EventStore, source_name: str = "upload.csv") -> dict:
    if not text.strip():
        raise ValueError("CSV file is empty")
    reader = csv.DictReader(io.StringIO(text))
    headers = set(reader.fieldnames or [])
    missing = sorted(REQUIRED_COLUMNS - headers)
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

    batch_id = str(uuid4())
    accepted = duplicates = rejected = total = 0
    errors = []
    organization_ids = set()
    staged_events = []

    for line_number, row in enumerate(reader, start=2):
        total += 1
        try:
            measurements_raw = json.loads(row["measurements_json"])
            if not isinstance(measurements_raw, dict):
                raise ValueError("measurements_json must be a JSON object")
            measurements = {
                name: SensorMeasurement.model_validate(value)
                for name, value in measurements_raw.items()
            }
            observed_at = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
            event = CanonicalSensorEvent(
                event_id=row["event_id"],
                organization_id=row["organization_id"],
                site_id=row["site_id"],
                asset_id=row["asset_id"],
                source_id=row["source_id"],
                source_protocol=row.get("source_protocol") or "csv",
                source_event_id=row.get("source_event_id") or None,
                observed_at=observed_at,
                sequence_number=int(row["sequence_number"]) if row.get("sequence_number") else None,
                quality=row.get("quality") or "good",
                measurements=measurements,
                metadata={"import_batch_id": batch_id, "source_name": source_name},
            )
            organization_ids.add(event.organization_id)
            staged_events.append(event)
        except (ValueError, TypeError, ValidationError) as error:
            rejected += 1
            errors.append({"line": line_number, "error": str(error)[:500]})

    if len(organization_ids) > 1:
        raise ValueError("A CSV import must contain events for exactly one organization")
    organization_id = next(iter(organization_ids)) if organization_ids else "unknown"
    for event in staged_events:
        if store.insert_event(event):
            accepted += 1
        else:
            duplicates += 1

    store.record_import_batch(
        batch_id, organization_id, source_name, total, accepted, duplicates, rejected
    )
    return {
        "batch_id": batch_id,
        "total_rows": total,
        "accepted_rows": accepted,
        "duplicate_rows": duplicates,
        "rejected_rows": rejected,
        "errors": errors[:100],
        "error_count": len(errors),
    }
