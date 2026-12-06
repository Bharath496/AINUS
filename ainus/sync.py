"""Retryable local-to-cloud replication command."""
import argparse
import json
import os
import sys

from pydantic import ValidationError

from .cloud_storage import PostgresCloudStore
from .event_schema import CanonicalSensorEvent
from .storage import EventStore


def sync_once(local_store, cloud_store, batch_size: int = 500) -> dict:
    pending = local_store.list_pending_cloud_events(batch_size)
    if not pending:
        return {"read": 0, "uploaded": 0, "already_present": 0, "pending": 0}
    local_ids = [item["local_id"] for item in pending]
    try:
        events = [
            CanonicalSensorEvent.model_validate(item["event"])
            for item in pending
        ]
        uploaded = cloud_store.insert_events(events)
        local_store.mark_cloud_synced(local_ids)
    except Exception as error:
        local_store.record_cloud_sync_failure(local_ids, str(error))
        raise
    return {
        "read": len(events),
        "uploaded": uploaded,
        "already_present": len(events) - uploaded,
        "pending": local_store.cloud_sync_stats()["pending"],
    }


def main():
    parser = argparse.ArgumentParser(description="Replicate local AINUS events to cloud PostgreSQL.")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--max-batches", type=int, default=20)
    args = parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 5000 or args.max_batches < 1:
        parser.error("batch-size must be 1..5000 and max-batches must be positive")
    database_url = os.getenv("AINUS_CLOUD_DATABASE_URL", "").strip()
    if not database_url:
        print("AINUS_CLOUD_DATABASE_URL is not configured.", file=sys.stderr)
        return 2
    local = EventStore(os.getenv("AINUS_DATABASE_PATH", "data/ainus.sqlite3"))
    try:
        cloud = PostgresCloudStore(database_url)
        totals = {"read": 0, "uploaded": 0, "already_present": 0}
        for _ in range(args.max_batches):
            result = sync_once(local, cloud, args.batch_size)
            for key in totals:
                totals[key] += result[key]
            if result["read"] == 0:
                break
        print(json.dumps({**totals, "sync_state": local.cloud_sync_stats()}, indent=2))
        return 0
    except (RuntimeError, ValueError, OSError, ValidationError) as error:
        print(f"AINUS cloud sync failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
