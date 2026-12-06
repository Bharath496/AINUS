# Security, privacy and operational safety

## Current status
The MVP is a local synthetic-data demonstration with durable SQLite event and inference storage and optional PostgreSQL replication. It still has no authentication, server-enforced tenant authorization, production encryption/key management or production secrets management. Do not expose it to the public internet or submit confidential plant data.

## Required before real data
- Authenticate users and services; enforce organization scope server-side.
- Apply least-privilege roles to assets, maintenance records and feedback.
- Encrypt transport and storage; keep secrets out of source control.
- Define retention, deletion, export and incident response procedures.
- Validate uploads, message sizes, sensor ranges and MQTT topic permissions.
- Audit access, model versions, recommendations and human decisions.
- Treat manuals, uploaded documents and sensor payloads as untrusted input.
- Prevent prompt injection and restrict AI tools to explicitly authorized read-only actions.
- Complete threat modeling, dependency scanning and penetration testing.

## Industrial safety boundary
AINUS must remain advisory. Do not connect model output directly to PLC, SCADA control paths, emergency stops, safety instrumented systems or machine actuators. A qualified operator/engineer must assess and approve maintenance actions under site procedures. Follow applicable industrial safety and cybersecurity requirements before deployment.


## Ingestion default

Unauthenticated canonical-event and CSV ingestion endpoints are disabled unless `AINUS_ENV=demo` is explicitly set. The application default is `production` (fail closed). Docker Compose opts into demo mode for local evaluation only. Do not set demo mode on a public deployment.
