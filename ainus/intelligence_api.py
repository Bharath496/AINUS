"""Demo-only API routes for AINUS's shared four-domain intelligence layer."""
from fastapi import APIRouter, HTTPException

from .config import settings
from .intelligence import (
    BehaviourObservation, EntityProfileInput, IntelligenceStore, LearningAttempt,
)

router = APIRouter(prefix="/api/intelligence", tags=["unified-intelligence"])
store = IntelligenceStore(settings.database_path)


def _require_demo() -> None:
    if settings.environment != "demo":
        raise HTTPException(
            status_code=503,
            detail="Intelligence write APIs remain disabled until authentication and tenant authorization are implemented.",
        )


@router.get("/summary")
def intelligence_summary():
    return {
        **store.summary(),
        "domains": ["personalized_intelligence", "early_risk_detection",
                    "adaptive_learning", "personalized_anomaly_detection"],
        "entity_types": ["individual", "learner", "asset", "organization"],
        "mode": "experimental_demo",
    }


@router.post("/profiles")
def create_or_update_profile(item: EntityProfileInput):
    _require_demo()
    return store.upsert_profile(item)


@router.get("/profiles/{entity_type}/{entity_id}")
def get_profile(entity_type: str, entity_id: str, organization_id: str):
    _require_demo()
    result = store.get_profile(organization_id, entity_type, entity_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Intelligence profile not found.")
    return result


@router.post("/observations")
def record_observation(item: BehaviourObservation):
    _require_demo()
    return store.observe(item)


@router.post("/learning/attempts")
def record_learning_attempt(item: LearningAttempt):
    _require_demo()
    return store.record_learning_attempt(item)
