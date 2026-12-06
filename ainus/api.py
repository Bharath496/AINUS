import asyncio
import csv
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .auth import oidc_tenant_middleware, require_api_access
from .event_schema import CanonicalSensorEvent
from .event_inference import event_to_observation
from .ingestion import import_csv_text
from .schemas import FeedbackRecord, SensorObservation
from .decision import build_recommendation
from .storage import EventStore
from .service import AINUSService
from .simulator import ASSETS, make_observation
from .intelligence_api import router as intelligence_router

service = AINUSService()
event_store = EventStore(settings.database_path)
UserRole = Literal["operator", "technician", "maintenance_manager", "plant_manager"]
MODEL_VERSION = "ainus-demo-baseline-v1"



def encode_sse(payload: dict) -> str:
    """Serialize one Server-Sent Event with the required blank-line terminator."""
    return f"data: {json.dumps(payload)}\n\n"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="AINUS API",
    description="Unified personalized, risk, adaptive-learning and anomaly intelligence — human-reviewed decision support.",
    version="0.1.0",
    lifespan=lifespan,
)
app.middleware("http")(oidc_tenant_middleware)

WEB_DIR = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
app.include_router(intelligence_router)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    if settings.environment != "demo":
        return {"status": "ok", "service": "AINUS", "mode": "authenticated",
                "safety": "human_review_required"}
    return {
        "status": "ok",
        "service": "AINUS",
        "ml_model_ready": service.ml.ready,
        "mode": "synthetic_demo",
        "safety": "human_review_required",
        "stored_sensor_events": event_store.count_events(),
        "stored_inference_runs": event_store.count_inference_runs(),
        "stored_feedback_records": event_store.count_feedback(),
        "ingestion_enabled": True,
        "cloud_storage_configured": bool(settings.cloud_database_url),
        "cloud_sync": event_store.cloud_sync_stats(),
        "cloud_inference_sync": event_store.cloud_inference_sync_stats(),
        "mqtt_rejection_count": event_store.count_mqtt_rejections(),
    }


@app.get("/api/assets")
def assets():
    return {
        "assets": ASSETS,
        "data_notice": "Demo asset registry; no real equipment connected.",
    }


@app.post("/api/events/ingest")
def ingest_event(event: CanonicalSensorEvent):
    require_api_access(("operator", "technician", "org_admin"))
    event = event.model_copy(update={"received_at": datetime.now(timezone.utc)})
    inserted = event_store.insert_event(event)
    return {"accepted": inserted, "duplicate": not inserted, "event_id": event.event_id}


@app.post("/api/ingest/csv")
async def ingest_csv(request: Request, filename: str = "upload.csv"):
    if settings.environment != "demo":
        raise HTTPException(status_code=503, detail="Authenticated ingestion is not enabled yet.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > settings.max_csv_bytes:
            raise HTTPException(status_code=413, detail="CSV upload exceeds configured size limit.")
        body.extend(chunk)
    try:
        csv_text = bytes(body).decode("utf-8-sig")
        return import_csv_text(csv_text, event_store, filename[:255])
    except UnicodeDecodeError as error:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from error
    except csv.Error as error:
        raise HTTPException(status_code=422, detail=f"Malformed CSV: {error}") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/storage/stats")
def storage_stats():
    identity = require_api_access(("org_admin",))
    if identity:
        return {"backend": "sqlite", "cloud_storage_configured": bool(settings.cloud_database_url),
                "note": "Detailed cross-tenant storage counts are available only in demo mode."}
    return {
        "backend": "sqlite",
        "sensor_event_count": event_store.count_events(),
        "inference_run_count": event_store.count_inference_runs(),
        "feedback_record_count": event_store.count_feedback(),
        "cloud_storage_configured": bool(settings.cloud_database_url),
        "cloud_sync": event_store.cloud_sync_stats(),
        "cloud_inference_sync": event_store.cloud_inference_sync_stats(),
        "mqtt_rejection_count": event_store.count_mqtt_rejections(),
        "note": "Local SQLite edge store; cloud replication runs separately through the retryable sync command.",
    }


@app.get("/api/sources/health")
def source_health(organization_id: str, stale_after_seconds: int = 300):
    require_api_access(("operator", "technician", "org_admin"))
    return {
        "organization_id": organization_id,
        "stale_after_seconds": max(1, min(stale_after_seconds, 86400)),
        "sources": event_store.source_health(organization_id, stale_after_seconds),
        "note": "Source health is derived from locally received events; no heartbeat protocol is configured yet.",
    }


@app.get("/api/inference/history")
def inference_history(organization_id: str, limit: int = 100):
    require_api_access(("operator", "technician", "org_admin"))
    bounded_limit = max(1, min(limit, 500))
    runs = event_store.list_inference_runs(organization_id, bounded_limit)
    return {
        "organization_id": organization_id,
        "count": len(runs),
        "runs": runs,
    }


@app.post("/api/inference/replay")
def replay_unprocessed_events(
    organization_id: str,
    user_role: UserRole = "operator",
    limit: int = 100,
):
    require_api_access(("technician", "org_admin"))
    bounded_limit = max(1, min(limit, 200))
    pending = event_store.list_unpredicted_events(organization_id, MODEL_VERSION, bounded_limit)
    completed = []
    rejected = []
    for item in pending:
        try:
            event = CanonicalSensorEvent.model_validate(item["event"])
            observation = event_to_observation(event, user_role=user_role)
            prediction = service.predict(observation)
            saved = event_store.save_inference(
                organization_id, event.event_id, event.asset_id, MODEL_VERSION, prediction
            )
            completed.append({
                "event_id": event.event_id,
                "inference_run_id": saved["run_id"],
                "created_at": saved["created_at"],
            })
        except ValueError as error:
            rejected.append({"event_id": item["event_id"], "reason": str(error)})
    return {
        "model_version": MODEL_VERSION,
        "scanned": len(pending),
        "completed": completed,
        "rejected": rejected,
        "remaining_note": "Call replay again to process the next bounded batch." if len(pending) == bounded_limit else None,
    }


@app.post("/api/events/{event_id}/predict")
def predict_stored_event(
    event_id: str,
    organization_id: str,
    user_role: UserRole = "operator",
    user_id: str | None = None,
):
    require_api_access(("operator", "technician", "org_admin"))
    payload = event_store.get_event(organization_id, event_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Stored event not found.")
    event = CanonicalSensorEvent.model_validate(payload)
    existing = event_store.get_inference(organization_id, event_id, MODEL_VERSION)
    if existing is not None:
        return {
            "event_id": event.event_id,
            "observed_at": event.observed_at.isoformat(),
            "model_version": MODEL_VERSION,
            "inference_run_id": existing["run_id"],
            "inference_created_at": existing["created_at"],
            "cached": True,
            "prediction": {
                **existing["prediction"],
                "recommended_actions": build_recommendation(
                    existing["prediction"]["risk_score"],
                    existing["prediction"]["possible_contributors"],
                    {"organization": existing["prediction"].get("personalization", {}).get("organization_context", {})},
                    user_role,
                ),
                "personalization": {
                    **existing["prediction"].get("personalization", {}),
                    "user_context": {
                        **existing["prediction"].get("personalization", {}).get("user_context", {}),
                        "user_id": user_id,
                        "role": user_role,
                        "scope": "role-based presentation only",
                    },
                },
            },
        }
    try:
        observation = event_to_observation(event, user_role=user_role, user_id=user_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    prediction = service.predict(observation)
    saved = event_store.save_inference(
        organization_id, event_id, event.asset_id, MODEL_VERSION, prediction
    )
    return {
        "event_id": event.event_id,
        "observed_at": event.observed_at.isoformat(),
        "model_version": MODEL_VERSION,
        "inference_run_id": saved["run_id"],
        "inference_created_at": saved["created_at"],
        "cached": False,
        "prediction": saved["prediction"],
    }


@app.post("/api/predict")
def predict(observation: SensorObservation):
    require_api_access(("operator", "technician", "org_admin"))
    return service.predict(observation)


@app.post("/api/feedback")
def feedback(record: FeedbackRecord):
    require_api_access(("operator", "technician", "org_admin"))
    item = record.model_dump()
    item["stored_as_training_label"] = False
    saved = event_store.save_feedback(item)
    return {
        "accepted": True,
        "feedback_id": saved["feedback_id"],
        "created_at": saved["created_at"],
        "message": (
            "Feedback stored locally for review; it is not automatically used as a training label."
        ),
    }


@app.get("/api/events")
async def events(user_role: UserRole = "operator"):
    if settings.environment != "demo":
        raise HTTPException(status_code=503, detail="Synthetic server-sent event stream is demo-only.")
    async def generate():
        tick = 0
        while True:
            for asset in ASSETS:
                observation = make_observation(asset, tick).model_copy(
                    update={"user_role": user_role}
                )
                result = service.predict(observation)
                payload = {
                    "observation": observation.model_dump(),
                    "prediction": result,
                }
                yield encode_sse(payload)
                tick += 1
            await asyncio.sleep(max(0.1, settings.event_interval_seconds))

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/feedback/summary")
def feedback_summary(organization_id: str | None = None, limit: int = 20):
    identity = require_api_access(("technician", "org_admin"))
    if identity:
        organization_id = identity.organization_id
    records = event_store.list_feedback(organization_id, limit)
    return {
        "total": event_store.count_feedback(organization_id),
        "returned": len(records),
        "records": records,
        "note": "Feedback is stored locally and is not automatically used as a training label.",
    }
