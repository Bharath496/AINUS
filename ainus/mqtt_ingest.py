"""TLS-only MQTT subscriber that persists canonical events before ACK."""
import argparse
import logging
import os
from urllib.parse import urlsplit

from pydantic import ValidationError

from .event_schema import CanonicalSensorEvent
from .storage import EventStore

LOGGER = logging.getLogger("ainus.mqtt")
TOPIC_FILTER = "ainus/v1/organizations/+/sites/+/assets/+/events"
MAX_PAYLOAD_BYTES = int(os.getenv("AINUS_MQTT_MAX_PAYLOAD_BYTES", "1048576"))


def parse_event_topic(topic: str) -> tuple[str, str, str]:
    parts = topic.split("/")
    if (
        len(parts) != 9
        or parts[0:3] != ["ainus", "v1", "organizations"]
        or parts[4] != "sites"
        or parts[6] != "assets"
        or parts[8] != "events"
        or any(not parts[index] for index in (3, 5, 7))
    ):
        raise ValueError("MQTT topic is outside the canonical AINUS topic contract")
    return parts[3], parts[5], parts[7]


def persist_mqtt_message(topic: str, payload: bytes, store: EventStore) -> dict:
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("MQTT payload exceeds configured maximum size")
    organization_id, site_id, asset_id = parse_event_topic(topic)
    try:
        event = CanonicalSensorEvent.model_validate_json(payload)
    except (ValidationError, ValueError) as error:
        raise ValueError(f"MQTT payload is not a valid canonical event: {error}") from error
    if (
        event.organization_id != organization_id
        or event.site_id != site_id
        or event.asset_id != asset_id
    ):
        raise ValueError("MQTT topic identity does not match canonical event identity")
    inserted = store.insert_event(event)
    return {
        "event_id": event.event_id,
        "accepted": inserted,
        "duplicate": not inserted,
    }


def run_subscriber(
    broker_url: str,
    username: str,
    password: str,
    client_id: str,
    store: EventStore,
    ca_file: str | None = None,
):
    parsed = urlsplit(broker_url)
    if parsed.scheme != "mqtts" or not parsed.hostname:
        raise ValueError("MQTT broker URL must use mqtts:// with TLS")
    if not username or not password or not client_id:
        raise ValueError("MQTT username, password and stable client ID are required")
    try:
        import paho.mqtt.client as mqtt
    except ImportError as error:
        raise RuntimeError("Install MQTT support with: pip install -e '.[mqtt]'") from error

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=False,
        protocol=mqtt.MQTTv311,
        manual_ack=True,
    )
    client.username_pw_set(username, password)
    client.tls_set(ca_certs=ca_file)
    client.reconnect_delay_set(min_delay=1, max_delay=120)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            LOGGER.error("MQTT broker rejected connection: %s", reason_code)
            return
        client.subscribe(TOPIC_FILTER, qos=1)
        LOGGER.info("Connected to MQTT broker; canonical event subscription active")

    def on_message(client, userdata, message):
        try:
            result = persist_mqtt_message(message.topic, message.payload, store)
            client.ack(message.mid, message.qos)
            LOGGER.info(
                "MQTT event persisted: event_id=%s duplicate=%s",
                result["event_id"],
                result["duplicate"],
            )
        except Exception as error:
            try:
                store.record_mqtt_rejection(message.topic, message.payload, str(error))
                client.ack(message.mid, message.qos)
                LOGGER.warning(
                    "MQTT message rejected and recorded in local dead-letter audit"
                )
            except Exception:
                LOGGER.exception(
                    "MQTT message could not be persisted or dead-lettered; left unacknowledged"
                )


    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(parsed.hostname, parsed.port or 8883, keepalive=60)
    client.loop_forever(retry_first_connection=True)


def main():
    parser = argparse.ArgumentParser(
        description="Persist canonical AINUS events from a TLS MQTT broker."
    )
    parser.add_argument("--database", default=os.getenv("AINUS_DATABASE_PATH", "data/ainus.sqlite3"))
    parser.add_argument("--broker-url", default=os.getenv("AINUS_MQTT_BROKER_URL", ""))
    parser.add_argument("--username", default=os.getenv("AINUS_MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("AINUS_MQTT_PASSWORD", ""))
    parser.add_argument("--client-id", default=os.getenv("AINUS_MQTT_CLIENT_ID", "ainus-edge-01"))
    parser.add_argument("--ca-file", default=os.getenv("AINUS_MQTT_CA_FILE") or None)
    args = parser.parse_args()
    if os.getenv("AINUS_ENV", "production") != "demo":
        parser.error("MQTT ingestion is demo-only until authenticated tenant authorization is implemented")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    store = EventStore(args.database)
    run_subscriber(
        args.broker_url,
        args.username,
        args.password,
        args.client_id,
        store,
        args.ca_file,
    )


if __name__ == "__main__":
    main()
