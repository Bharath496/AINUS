"""Retryable local-to-cloud replication command."""
import argparse
import json
import sys

from .config import settings
from .cloud_storage import PostgresCloudStore
from .event_schema import CanonicalSensorEvent
from .storage import EventStore


def sync_once(local_store, cloud_store, batch_size: int = 500) -> dict:
    pending_events = local_store.list_pending_cloud_events(batch_size)
    pending_inferences = local_store.list_pending_cloud_inferences(batch_size)
    if not pending_events and not pending_inferences:
        return {
            "events_read": 0, "events_uploaded": 0, "events_already_present": 0,
            "inferences_read": 0, "inferences_uploaded": 0,
            "inferences_already_present": 0, "pending_events": 0,
            "pending_inferences": 0, "read": 0, "uploaded": 0,
            "already_present": 0,
        }

    event_ids = [item["local_id"] for item in pending_events]
    inference_ids = [item["local_id"] for item in pending_inferences]
    events_uploaded = 0
    inferences_uploaded = 0
    try:
        events = [
            CanonicalSensorEvent.model_validate(item["event"])
            for item in pending_events
        ]
        if events:
            events_uploaded = cloud_store.insert_events(events)
            local_store.mark_cloud_synced(event_ids)
        if pending_inferences:
            inferences_uploaded = cloud_store.insert_inference_runs(pending_inferences)
            local_store.mark_cloud_inferences_synced(inference_ids)
    except Exception as error:
        local_store.record_cloud_sync_failure(event_ids, str(error))
        local_store.record_cloud_inference_sync_failure(inference_ids, str(error))
        raise

    return {
        "events_read": len(pending_events),
        "events_uploaded": events_uploaded,
        "events_already_present": len(pending_events) - events_uploaded,
        "inferences_read": len(pending_inferences),
        "inferences_uploaded": inferences_uploaded,
        "inferences_already_present": len(pending_inferences) - inferences_uploaded,
        "pending_events": local_store.cloud_sync_stats()["pending"],
        "pending_inferences": local_store.cloud_inference_sync_stats()["pending"],
        "read": len(pending_events),
        "uploaded": events_uploaded,
        "already_present": len(pending_events) - events_uploaded,
    }


def main():
    parser = argparse.ArgumentParser(description="Replicate local AINUS events to cloud PostgreSQL.")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--max-batches", type=int, default=20)
    args = parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 5000 or args.max_batches < 1:
        parser.error("batch-size must be 1..5000 and max-batches must be positive")
    database_url = settings.cloud_database_url.strip()
    if not database_url:
        print("AINUS_CLOUD_DATABASE_URL is not configured.", file=sys.stderr)
        return 2
    local = EventStore(settings.database_path)
    try:
        cloud = PostgresCloudStore(database_url)
        totals = {"events_read": 0, "events_uploaded": 0, "events_already_present": 0, "inferences_read": 0, "inferences_uploaded": 0, "inferences_already_present": 0}
        for _ in range(args.max_batches):
            result = sync_once(local, cloud, args.batch_size)
            for key in totals:
                totals[key] += result[key]
            if result["events_read"] == 0 and result["inferences_read"] == 0:
                break
        print(json.dumps({
            **totals,
            "event_sync_state": local.cloud_sync_stats(),
            "inference_sync_state": local.cloud_inference_sync_stats(),
        }, indent=2))
        return 0
    except Exception as error:
        print(f"AINUS cloud sync failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
