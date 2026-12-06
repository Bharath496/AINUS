import pytest

from ainus.event_schema import CanonicalSensorEvent
from ainus.mqtt_ingest import parse_event_topic, persist_mqtt_message
from ainus.storage import EventStore


def make_payload():
    return CanonicalSensorEvent(
        event_id="mqtt-event-1",
        organization_id="org-a",
        site_id="site-a",
        asset_id="motor-a",
        source_id="gateway-a",
        source_protocol="mqtt",
        observed_at="2026-01-01T00:00:00Z",
        measurements={"temperature_c": {"value": 65, "unit": "Cel"}},
    ).model_dump_json().encode()


def test_mqtt_topic_contract_and_payload_identity(tmp_path):
    topic = "ainus/v1/organizations/org-a/sites/site-a/assets/motor-a/events"
    assert parse_event_topic(topic) == ("org-a", "site-a", "motor-a")
    store = EventStore(tmp_path / "mqtt.sqlite3")
    first = persist_mqtt_message(topic, make_payload(), store)
    second = persist_mqtt_message(topic, make_payload(), store)
    assert first["accepted"] is True
    assert second["duplicate"] is True
    assert store.count_events("org-a") == 1


def test_mqtt_rejects_topic_payload_identity_mismatch(tmp_path):
    topic = "ainus/v1/organizations/org-b/sites/site-a/assets/motor-a/events"
    with pytest.raises(ValueError, match="does not match"):
        persist_mqtt_message(topic, make_payload(), EventStore(tmp_path / "mqtt.sqlite3"))


def test_mqtt_rejects_noncanonical_topics():
    with pytest.raises(ValueError, match="topic"):
        parse_event_topic("ainus/v1/organizations/+/events")


def test_mqtt_requires_tls_broker_url(tmp_path):
    from ainus.mqtt_ingest import run_subscriber

    with pytest.raises(ValueError, match="mqtts"):
        run_subscriber(
            "mqtt://broker.example:1883",
            "user",
            "password",
            "ainus-test",
            EventStore(tmp_path / "mqtt.sqlite3"),
        )



def test_invalid_mqtt_payload_can_be_audited_without_storing_raw_content(tmp_path):
    store = EventStore(tmp_path / "mqtt-dlq.sqlite3")
    payload = b"not-json-secret-payload"
    store.record_mqtt_rejection(
        "ainus/v1/organizations/org-a/sites/site-a/assets/motor-a/events",
        payload,
        "invalid JSON",
    )
    assert store.count_mqtt_rejections() == 1
    import sqlite3

    connection = sqlite3.connect(store.database_path)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(mqtt_rejections)")}
    row = connection.execute(
        "SELECT payload_sha256, payload_size_bytes, error FROM mqtt_rejections"
    ).fetchone()
    connection.close()
    assert "payload" not in columns
    assert row[1] == len(payload)
    assert row[2] == "invalid JSON"


def test_mqtt_payload_size_limit_is_enforced(tmp_path, monkeypatch):
    import ainus.mqtt_ingest as mqtt_ingest

    monkeypatch.setattr(mqtt_ingest, "MAX_PAYLOAD_BYTES", 4)
    with pytest.raises(ValueError, match="maximum size"):
        persist_mqtt_message(
            "ainus/v1/organizations/org-a/sites/site-a/assets/motor-a/events",
            b"12345",
            EventStore(tmp_path / "mqtt-limit.sqlite3"),
        )
