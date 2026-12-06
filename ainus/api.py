import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .schemas import FeedbackRecord, SensorObservation
from .service import AINUSService
from .simulator import ASSETS, make_observation

service = AINUSService()
feedback_records = []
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
    }


@app.get("/api/assets")
def assets():
    return {
        "assets": ASSETS,
        "data_notice": "Demo asset registry; no real equipment connected.",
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
