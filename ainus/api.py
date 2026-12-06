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
from .event_schema import CanonicalSensorEvent
from .ingestion import import_csv_text
from .schemas import FeedbackRecord, SensorObservation
from .storage import EventStore
from .service import AINUSService
from .simulator import ASSETS, make_observation

service = AINUSService()
feedback_records = []
event_store = EventStore(settings.database_path)
UserRole = Literal["operator", "technician", "maintenance_manager", "plant_manager"]


def encode_sse(payload: dict) -> str:
    """Serialize one Server-Sent Event with the required blank-line terminator."""
    return f"data: {json.dumps(payload)}\n\n"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="AINUS API",
    description="Adaptive industrial operational intelligence — decision support only.",
    version="0.1.0",
    lifespan=lifespan,
)
WEB_DIR = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "AINUS",
        "ml_model_ready": service.ml.ready,
        "mode": "synthetic_demo",
        "safety": "human_review_required",
        "stored_sensor_events": event_store.count_events(),
        "ingestion_enabled": settings.environment == "demo",
    }


@app.get("/api/assets")
def assets():
    return {
        "assets": ASSETS,
        "data_notice": "Demo asset registry; no real equipment connected.",
    }


@app.post("/api/events/ingest")
def ingest_event(event: CanonicalSensorEvent):
    if settings.environment != "demo":
        raise HTTPException(status_code=503, detail="Authenticated ingestion is not enabled yet.")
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
    return {
        "backend": "sqlite",
        "sensor_event_count": event_store.count_events(),
        "note": "Local demo storage; do not expose without authentication and tenant authorization.",
    }

@app.post("/api/predict")
def predict(observation: SensorObservation):
    return service.predict(observation)


@app.post("/api/feedback")
def feedback(record: FeedbackRecord):
    if len(feedback_records) >= max(1, settings.max_feedback_records):
        feedback_records.pop(0)
    item = record.model_dump()
    item["stored_as_training_label"] = False
    feedback_records.append(item)
    return {
        "accepted": True,
        "message": (
            "Feedback recorded for review; it is not automatically used as a training label."
        ),
    }


@app.get("/api/events")
async def events(user_role: UserRole = "operator"):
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
def feedback_summary():
    return {"total": len(feedback_records), "records": feedback_records[-20:]}
