from ainus.event_schema import CanonicalSensorEvent
from ainus.storage import EventStore
from ainus.sync import sync_once


class FakeCloudStore:
    def __init__(self):
        self.events = set()

    def insert_events(self, events):
        inserted = 0
        for event in events:
            key = (event.organization_id, event.event_id)
            if key not in self.events:
                self.events.add(key)
                inserted += 1
        return inserted


def make_event(event_id):
    return CanonicalSensorEvent(
        event_id=event_id,
        organization_id="org-a",
        site_id="site-a",
        asset_id="motor-a",
        source_id="gateway-a",
        observed_at="2026-01-01T00:00:00Z",
        measurements={"temperature_c": {"value": 65, "unit": "Cel"}},
    )


def test_local_to_cloud_sync_is_idempotent_and_marks_local_rows(tmp_path):
    local = EventStore(tmp_path / "edge.sqlite3")
    cloud = FakeCloudStore()
    local.insert_events([make_event("event-1"), make_event("event-2")])

    first = sync_once(local, cloud, batch_size=1)
    second = sync_once(local, cloud, batch_size=10)
    third = sync_once(local, cloud, batch_size=10)

    assert first["uploaded"] == 1
    assert second["uploaded"] == 1
    assert third["read"] == 0
    assert local.cloud_sync_stats() == {
        "total": 2, "synced": 2, "pending": 0, "failed": 0
    }
    assert len(cloud.events) == 2


def test_failed_cloud_sync_keeps_events_pending_and_records_error(tmp_path):
    class BrokenCloud:
        def insert_events(self, events):
            raise ConnectionError("cloud unavailable")

    local = EventStore(tmp_path / "edge.sqlite3")
    local.insert_event(make_event("event-retry"))
    try:
        sync_once(local, BrokenCloud())
    except ConnectionError:
        pass
    else:
        raise AssertionError("Cloud failure should propagate to caller")

    stats = local.cloud_sync_stats()
    assert stats["pending"] == 1
    assert stats["failed"] == 1



def test_cloud_store_requires_tls_before_attempting_network_connection():
    import pytest

    from ainus.cloud_storage import PostgresCloudStore

    with pytest.raises(ValueError, match="TLS"):
        PostgresCloudStore("postgresql://user:password@host.example/db")



def test_cloud_backup_requires_direct_tls_connection():
    import pytest

    from ainus.cloud_backup import backup_cloud

    with pytest.raises(ValueError, match="direct"):
        backup_cloud(
            "postgresql://user:password@ep-example-pooler.region.aws.neon.tech/db?sslmode=require",
            "backups",
        )
