# AINUS architecture

## Product boundary
AINUS is a decision-support platform. The MVP consumes simulated observations and produces ranked signals for human review. It does not connect to PLC/SCADA control paths and has no actuator interface.

## Logical components
1. Connectors: synthetic generator today; future approved CSV, MQTT and vendor APIs.
2. Validation: Pydantic schemas reject malformed or out-of-range observations.
3. Feature context: sensor features plus separate organization and asset profiles.
4. ML: Isolation Forest anomaly score and Random Forest fault-classification baseline.
5. DL research: optional LSTM autoencoder for sequence reconstruction experiments.
6. Decision layer: transparent risk fusion and context-aware action templates.
7. Human feedback: outcomes are recorded separately, not automatically treated as ground truth.
8. Presentation: FastAPI endpoints and browser dashboard.

## Data boundaries
Organization and asset identifiers scope personalization. The current in-memory store is a single-process demo. Production requires tenant-scoped persistence, authorization, encryption, retention policies and audit events.

## Production evolution
Add a durable event broker, time-series database, model registry, background workers, observability and a documented deployment topology only when real deployment requirements justify them.
