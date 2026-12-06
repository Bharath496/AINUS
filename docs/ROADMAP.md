# AINUS delivery roadmap

AINUS is developed in eight gated stages. A stage is complete only when implementation, automated tests, security checks and required external validation all pass. A code checkbox does not imply real-world model validity or production approval.

## 1. Shared recommendation and reasoning engine
- [x] Evidence-linked, explainable recommendation objects
- [x] Context-aware guidance for anomaly and learning domains
- [x] Human-review requirement and uncertainty notices
- [x] Persistent human feedback separated from ground-truth labels
- [x] Feedback-aware review signals; no automatic model retraining
- [x] Persisted recommendation lineage with idempotency and engine versions
- [ ] Outcome evaluation and recommendation policy analytics
- [ ] Role/consent-aware recommendation policies

## 2. Early-risk prediction pipeline
- [x] Longitudinal entity history and robust deviation screening
- [x] Recent-trend screening with minimum-history safeguards
- [x] Explainable signals and explicit unknown state
- [ ] Domain-specific forecasting and calibrated uncertainty
- [ ] Temporal/group-held-out validation on documented real-world datasets
- [ ] Alert lifecycle, acknowledgement and escalation

## 3. Historical personalization and feedback
- [x] Organization/entity/domain-scoped profiles and observations
- [x] Per-entity robust baselines and bounded history retrieval
- [x] Persistent human recommendation feedback
- [x] Feedback influences review prioritization, not automatic training labels
- [ ] Time-aware preference and behaviour models
- [ ] Consent, retention and feedback outcome/bias evaluation

## 4. Adaptive learning and knowledge-gap analysis
- [x] Persistent learner-skill mastery heuristic
- [x] Educator-supplied prerequisite graph planner
- [x] Personalized next-skill selection and prerequisite blocking
- [x] Cycle and invalid-prerequisite validation
- [ ] Rich knowledge-tracing model comparison
- [ ] Validated content recommendation and spaced-retrieval policy
- [ ] Educator/learner evaluation using consented real outcomes

## 5. Unified four-domain dashboard
- [x] Four-domain product overview and shared intelligence status panel
- [x] Interactive synthetic scenario lab for all four capabilities
- [x] Existing industrial asset stream, assessment and CSV ingestion retained
- [ ] Interactive personal, risk, learning and anomaly workspaces
- [ ] Cross-domain drill-down, accessible charts, export and browser tests

## 6. Authentication, consent, privacy and tenant isolation
- [x] APIs fail closed: explicit demo mode locally; verified OIDC required outside demo
- [x] Organization-scoped intelligence keys
- [x] Local entity export and deletion endpoints
- [x] Versioned purpose-specific consent receipts and withdrawal; personal/learner observation writes require current consent
- [x] OIDC JWT signature, issuer, audience, expiry and subject verification
- [x] Verified organization claim matched against request query/body tenant IDs
- [x] Route-level role gates for platform_admin, org_admin, operator, technician, educator and guardian
- [x] Learner-self and explicit guardian-to-learner authorization for profile reads and privacy export/deletion
- [x] Explicit `owns`, `operates` or `maintains` asset assignment for selected asset profile, observation, assessment, feedback and history routes; asset deletion is administrator-only
- [ ] Complete record-level authorization coverage across every API route
- [ ] Browser login/session integration and tenant identity from verified claims throughout persistence
- [x] Append-only metadata audit of authenticated API requests and denials with tenant-scoped admin read endpoint
- [x] Consent grant/withdrawal, recommendation feedback, learning activity/path and privacy export/deletion audit events
- [ ] Model-version and verified-outcome audit events; external tamper protection
- [ ] Cloud deletion propagation, retention and backup lifecycle
- [ ] Threat model and independent security review

## 7. Real-world validation
- [x] Synthetic smoke-test benchmark and data provenance boundary
- [x] Candidate CC BY 4.0 activity and learning-analytics datasets catalogued with license cautions
- [x] Add source-specific OULAD, HARTH and UCI hydraulic test-rig adapters, schema validation and SHA-256 utilities (raw files remain user-provided)
- [x] Add deterministic learner/subject group-holdout split utility and baseline classification metrics
- [x] Add reproducible Random Forest baseline evaluators (learner/subject group holdout and hydraulic chronological holdout) with source SHA-256 manifest output
- [ ] Download, checksum and ingest authorized real dataset files; record actual source versions and checksums
- [x] Implement learner/subject group-disjoint and hydraulic chronological holdout evaluation protocols
- [ ] Execute on checksum-recorded original dataset downloads; assess class coverage, repeated-seed stability and subgroup performance
- [ ] Calibration, confidence intervals, subgroup and domain-shift analysis
- [ ] Reproducibility, independent review and partner pilot acceptance

## 8. Deployment, monitoring, backups and recovery
- [x] Containerized local deployment and CI
- [x] Local SQLite and cloud PostgreSQL backup utilities with checksums
- [ ] User-provisioned cloud database and live connector verification
- [ ] Automated off-device backup schedule and restore drills
- [ ] Production secrets, observability, alerting and SLOs
- [ ] Load, resilience, disaster-recovery and security acceptance
- [ ] Production runbooks, rollback and operational sign-off

## Differentiators to build into AINUS
- **Personal baselines:** compare each entity with its own history and context, not only global thresholds.
- **Evidence-linked recommendations:** every suggestion carries the signals and rationale behind it.
- **Uncertainty-aware intelligence:** show insufficient data and unknown states rather than false confidence.
- **Counterfactual explanations:** when validated, show which feature changes would alter a recommendation.
- **Feedback provenance:** separate reviewer feedback, verified outcomes and model labels.
- **Typed cross-domain knowledge graph:** connect skills, assets, events, risks and interventions only through explicit relationships and tenant permissions.
- **Privacy-first learning:** consent, purpose limitation, export/deletion and data minimization are core platform capabilities.
- **Human-in-the-loop outcome learning:** learn from verified outcomes, not unverified clicks.
- **Model/data lineage:** version models, feature sets, datasets, evaluations and recommendation policies.
- **Edge-to-cloud continuity:** remain locally resilient and synchronize safely when connectivity returns.

## Completion gate
AINUS is complete only after all eight stages are implemented and all applicable checks pass. External dependencies must also be verified: actual cloud project, live connectors, authorized datasets, identity provider, production hosting and restore drills. Until then, status remains **in development**. A successful CI run alone is not a completion claim.

AINUS remains decision support. It must not directly actuate equipment or replace qualified human decisions.
