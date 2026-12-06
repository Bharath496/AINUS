# Security, privacy and operational safety

## Current status
AINUS has a local synthetic-data demo mode, durable SQLite event/inference storage, optional PostgreSQL replication and an OIDC JWT verification foundation for non-demo API routes. The OIDC middleware validates signature, issuer, audience, expiry, subject and organization claim, and checks caller-supplied organization IDs in query parameters and JSON bodies against the verified claim. This is not complete production authorization: learner-self and guardian-to-learner authorization is implemented for profile reads and privacy export/deletion. Explicit asset assignment checks now protect asset profile reads, observation/assessment, feedback and related history; asset intelligence deletion remains administrator-only. Coverage across every API route, database-level row security, browser session integration, production key management, secret rotation and independent security review remain outstanding. Authenticated API requests and denials now generate metadata-only append-only audit events in local SQLite; administrators can read their tenant's events through the audit endpoint. Audit storage is not yet externally replicated or tamper-evident against a privileged host/database administrator. Do not expose demo mode to the public internet or submit confidential plant data.

## Required before real data
- [x] Verify OIDC bearer tokens and match request organization IDs to verified tenant claims at the API boundary.
- [x] Apply route-level role gates for platform_admin, org_admin, operator, technician, educator and guardian claims.
- [ ] Enforce resource-level ownership, learner-self access, asset assignments and per-record least privilege.
- [ ] Derive tenant identity directly in every persistence operation and add database-level row security.\n- [ ] Enforce record-level ownership, learner-self access, guardian-to-learner relationships and asset assignments.
- Apply least-privilege roles to assets, maintenance records and feedback.
- Encrypt transport and storage; keep secrets out of source control.
- Define retention, deletion, export and incident response procedures.
- Validate uploads, message sizes, sensor ranges and MQTT topic permissions.
- [x] Append-only metadata audit for authenticated API requests and denials, consent grant/withdrawal, feedback, learning activity/path and privacy export/deletion; tenant-scoped administrator audit-history endpoint.
- [ ] Model-version and verified-outcome audit events; external tamper protection.
- Treat manuals, uploaded documents and sensor payloads as untrusted input.
- Prevent prompt injection and restrict AI tools to explicitly authorized read-only actions.
- Complete threat modeling, dependency scanning and penetration testing.

## Industrial safety boundary
AINUS must remain advisory. Do not connect model output directly to PLC, SCADA control paths, emergency stops, safety instrumented systems or machine actuators. A qualified operator/engineer must assess and approve maintenance actions under site procedures. Follow applicable industrial safety and cybersecurity requirements before deployment.


## Ingestion default

CSV ingestion and synthetic event streaming are demo-only. Canonical JSON event ingestion and unified intelligence APIs require OIDC authentication outside demo mode. Configure `AINUS_OIDC_ISSUER`, `AINUS_OIDC_AUDIENCE` and `AINUS_OIDC_JWKS_URL`; tokens must carry `organization_id` or `org_id`. The application default is `production` (fail closed). Docker Compose opts into demo mode for local evaluation only. Do not set demo mode on a public deployment.
