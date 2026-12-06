# AINUS — Adaptive Industrial Intelligence Platform

AINUS is a research-oriented platform for asset-aware operational risk intelligence. It combines machine learning, optional deep learning, operational context and human feedback to help industrial teams investigate equipment anomalies and prioritize maintenance.

> **Safety boundary:** AINUS is decision support, not a safety controller. It must never control industrial equipment. Predictions are estimates, not guarantees. A qualified person must verify every intervention.

## Current MVP
- FastAPI service with health, asset, prediction, event-stream and feedback endpoints.
- Deterministic synthetic sensor simulator.
- ML baseline: Isolation Forest anomaly scoring and Random Forest fault classification.
- Per-asset rolling baseline and organization context.
- Optional PyTorch LSTM autoencoder experiment.
- Browser dashboard with selectable operator, technician, maintenance-manager and plant-manager views; tests, Docker and CI.

The simulator and trained models use **synthetic data only**. They do not demonstrate industrial accuracy and must not be represented as validated failure predictors.

## Run locally (Python 3.11+)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn ainus.api:app --reload
```
Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs.

```bash
pytest
python -m ainus.ml.train --output artifacts
```
Optional DL experiment: `pip install -e ".[deep-learning]" && python -m ainus.dl.train`.

## API
- `GET /api/health`
- `GET /api/assets`
- `POST /api/predict`
- `GET /api/events` (Server-Sent Events)
- `POST /api/feedback`
- `GET /api/feedback/summary`

Example `POST /api/predict`:
```json
{"organization_id":"demo-factory","asset_id":"press-01","temperature":78.2,"vibration":0.62,"pressure":5.1,"current":12.4,"operating_hours":1830}
```

## Personalization model
1. Organization context: operating priorities and configured maintenance windows.
2. Asset context: an individual asset's rolling sensor baseline.
3. Employee context: role-aware recommendations for operator, technician, maintenance manager and plant manager; this is presentation guidance, not an assessment of competence.
4. Decision context: human-reviewed outcomes are recorded separately and are not silently converted into training labels.

Current profiles and feedback are held in process memory. This is a single-process demo, not a secure multi-tenant deployment. Do not submit confidential or real plant data.

## Research objective
Test whether asset-specific adaptation and organization context improve anomaly triage over a global baseline, especially under limited labels and domain shift. Use machine-separated, time-ordered splits; report precision, recall, PR-AUC, false alerts per asset-hour, warning lead time and calibration. See [research protocol](docs/RESEARCH.md).

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Research and validation protocol](docs/RESEARCH.md)
- [Industrial integration boundary](docs/INTEGRATION.md)
- [Delivery roadmap](docs/ROADMAP.md)
- [Security and safety](docs/SECURITY.md)

## Roadmap honesty
The repository contains a runnable research MVP. Real industrial data integrations, authentication, durable tenant isolation, calibrated models, production monitoring and independent industrial validation remain future work. See the roadmap; no future capability is represented as shipped.

## License
MIT. See [LICENSE](LICENSE).
