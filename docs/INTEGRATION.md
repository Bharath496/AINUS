# AINUS integration boundary and canonical event contract

## Purpose

This document defines how future industrial sources can feed AINUS without coupling protocol-specific code to prediction logic. The current application still uses a synthetic simulator for its dashboard stream. A separately runnable MQTT subscriber is implemented for controlled demo integration; no live industrial broker or plant has been connected or validated.

## Target flow

```text
PLC / sensor / historian
        |
        | site-approved read-only interface
        v
OT edge gateway (protocol adapter)
        |
        | authenticated, encrypted, outbound connection
        v
AINUS ingestion boundary
        |
        +--> schema validation + unit normalization
        +--> timestamp / sequence / quality checks
        +--> durable event log + deduplication
        +--> tenant and asset authorization
        |
        v
Feature pipeline --> model inference --> policy / recommendation engine
        |                                      |
        v                                      v
Model and data monitoring                human review queue
                                               |
                                               v
                                      reviewed disposition / audit
```

The gateway should sit in a site-approved OT/DMZ boundary. AINUS must not create a route from the application tier into machine-control networks. Predictions and recommendations are not commands.

## Adapter strategy

### OPC UA

Prefer OPC UA where the plant already exposes governed information models. Its information, message, communication and conformance models support interoperable industrial data exchange. Use a least-privilege read-only identity, explicit endpoint allowlists, certificate validation, bounded subscriptions and a documented mapping from namespace/node identifiers to AINUS asset and sensor IDs.

Reference: https://reference.opcfoundation.org/specs/OPC-10000-1/4/

### MQTT

Use MQTT when a site already operates a broker or edge gateway. Require TLS, per-client credentials or certificates, topic ACLs, message-size limits, bounded queues, QoS selected to the use case, and explicit retention/expiry behavior. MQTT is a transport, not a data model or authorization system by itself.

Reference: https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html

AINUS includes `ainus/mqtt_ingest.py`, an optional Paho MQTT subscriber. It accepts only TLS `mqtts://` brokers, requires a username/password and stable client ID, subscribes to the fixed canonical topic shape `ainus/v1/organizations/{org}/sites/{site}/assets/{asset}/events` at QoS 1, limits payload size, and verifies that topic identity matches the canonical event body. It uses manual acknowledgements: a valid event is acknowledged only after its local SQLite transaction commits. Repeated deliveries are harmless because event IDs are unique per organization. Invalid messages are recorded in a local dead-letter audit table by topic, checksum, byte size and error (not raw payload), then acknowledged; if the audit write fails, the message remains unacknowledged.

Install `pip install -e ".[mqtt]"`, set `AINUS_ENV=demo`, and provide `AINUS_MQTT_BROKER_URL=mqtts://broker.example:8883`, `AINUS_MQTT_USERNAME`, `AINUS_MQTT_PASSWORD`, and a unique `AINUS_MQTT_CLIENT_ID`. Optional custom CA: `AINUS_MQTT_CA_FILE`. Run `python -m ainus.mqtt_ingest`. The connector has unit tests with a fake local store; live broker authentication, reconnect behavior, broker ACLs and plant network controls remain unverified. Do not connect to a production OT network until those controls are approved.

### Sparkplug B

Consider Sparkplug for sites that use MQTT and need standardized topic namespaces, device/node lifecycle state and metric metadata. Map its birth/death and data messages into AINUS source-health and event-quality fields. Never subscribe to command topics or implement NCMD/DCMD publishing in the AINUS adapter.

Reference: https://www.eclipse.org/tahu/spec/

## Canonical observation contract

Every adapter must normalize to a versioned envelope with:

- `schema_version`: explicit contract version.
- `event_id`: globally unique or deterministically derived idempotency key.
- `organization_id`, `site_id`, `asset_id`: server-authorized tenant hierarchy.
- `source_id`, `source_protocol`, `source_event_id`: traceable provenance.
- `observed_at`: source timestamp in UTC with timezone information.
- `received_at`: ingestion timestamp assigned by AINUS.
- `sequence_number`: source sequence where available.
- `quality`: good, uncertain, bad, stale or missing, with reason.
- `measurements`: named values with numeric value, unit, and sensor/channel identity.
- `operating_context`: optional speed, load, product, recipe or operating mode.
- `metadata`: bounded, schema-validated, non-secret metadata.

The current `SensorObservation` schema is a demo inference payload, not yet this canonical contract. Do not silently treat its five generic features as a universal industrial schema.

## Ingestion invariants

1. Tenant, site and asset ownership are resolved server-side. Never trust a client-supplied organization ID as authorization.
2. Reject unknown schema versions, invalid units, NaN/infinity, out-of-range values, malformed timestamps and oversized payloads.
3. Preserve source timestamps and record ingestion timestamps separately. Detect clock skew and out-of-order events.
4. Make retries idempotent using event IDs. Record duplicate and rejected-event counts.
5. Store original source payload only when the data agreement permits it; otherwise retain normalized fields and provenance.
6. Distinguish missing, stale, uncertain and bad-quality readings. Do not convert them to zero.
7. Apply per-tenant retention and deletion policies. Encrypt transport and persistent storage.
8. Backpressure and broker outages must not silently drop data. Expose queue depth, lag, rejection and connection-health metrics.

## Security and safety controls

- Use NIST SP 800-82 Rev. 3 as a baseline reference for OT-specific security safeguards; review the Rev. 4 initial public draft separately and do not treat a draft as a finalized standard.
- Align condition-monitoring information processing and presentation with the applicable parts of ISO 13374; verify the licensed standard text before claiming conformance.

- Apply network segmentation and risk-based zones/conduits consistent with the site's industrial cybersecurity program and applicable ISA/IEC 62443 guidance.
- Inbound integration is read-only. No PLC, SCADA, safety-instrumented-system or actuator write access.
- Keep credentials in a secrets manager, rotate them, and scope them per source/site.
- Log source identity, schema version, event ID, access decision, model version and resulting recommendation.
- Treat sensor metadata and uploaded files as untrusted data; never interpret them as executable instructions.
- Run a threat model and site cybersecurity review before connecting to any operational network.

References:
- ISA/IEC 62443 series: https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series
- NIST SP 800-82 Rev. 3: https://csrc.nist.gov/pubs/sp/800/82/r3/final
- ISO 13374-1: https://www.iso.org/standard/21832.html
- NIST AI RMF: https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-ai-rmf-10

## Implementation sequence

1. Implement a canonical schema and deterministic validation tests.
2. Add durable event storage, tenant-aware uniqueness constraints and retention.
3. Add CSV import as a controlled offline adapter, including preview, validation errors and explicit import confirmation.
4. Add source-health and data-quality observability.
5. Add a broker abstraction and a mock MQTT adapter in integration tests.
6. Add OPC UA only against a test server or approved sandbox, with read-only security policies.
7. Complete threat modelling, access-control testing and shadow-mode acceptance criteria before any plant pilot.

## Non-goals

- No machine actuation, control loops, emergency-stop integration or PLC writes.
- No assumption that all industrial systems use the same sensors or units.
- No claim that a protocol connection makes a model accurate or an integration safe by itself.
