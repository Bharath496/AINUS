"""Demo-only API routes for AINUS's shared four-domain intelligence layer."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .config import settings
from .reasoning import build_recommendations
from .risk import assess_early_risk
from .learning import build_learning_path
from .feedback import FeedbackStore
from .intelligence import (
    BehaviourObservation, EntityProfileInput, IntelligenceStore, LearningAttempt,
)

router = APIRouter(prefix="/api/intelligence", tags=["unified-intelligence"])
store = IntelligenceStore(settings.database_path)
feedback_store = FeedbackStore(settings.database_path)


class RecommendationFeedbackInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    entity_type: str
    entity_id: str = Field(min_length=1, max_length=128)
    recommendation_code: str = Field(min_length=1, max_length=100)
    outcome: str = Field(pattern="^(helpful|not_helpful|not_applicable)$")
    reviewer_id: str = Field(min_length=1, max_length=128)
    notes: str = Field(default="", max_length=1000)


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


@router.post("/assess")
def assess_entity(item: BehaviourObservation):
    _require_demo()
    observation = store.observe(item)
    history = store.recent_observations(
        item.organization_id, item.entity_type, item.entity_id, item.domain, 100
    )
    prior = [row["features"] for row in history if row["observation_id"] != item.observation_id]
    risk = assess_early_risk(prior, item.features)
    recommendations = build_recommendations(
        entity_type=item.entity_type,
        domain=item.domain,
        assessments=observation["feature_assessments"],
        context={"baseline_samples": len(prior)},
        feedback={
            "positive_count": feedback_store.summary(
                item.organization_id, item.entity_type, item.entity_id
            )["helpful"],
            "negative_count": feedback_store.summary(
                item.organization_id, item.entity_type, item.entity_id
            )["not_helpful"],
        },
    )
    return {
        "observation": observation,
        "early_risk": risk,
        "recommendation_engine": recommendations,
        "human_review_required": True,
    }


class LearningPathRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    learner_id: str = Field(min_length=1, max_length=128)
    curriculum: list[dict] = Field(min_length=1, max_length=300)
    target_skill: str | None = Field(default=None, max_length=128)


@router.post("/learning/path")
def adaptive_learning_path(item: LearningPathRequest):
    _require_demo()
    mastery = store.learner_mastery(item.organization_id, item.learner_id)
    try:
        return build_learning_path(
            item.curriculum, mastery, target_skill=item.target_skill
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/feedback")
def record_recommendation_feedback(item: RecommendationFeedbackInput):
    _require_demo()
    return feedback_store.record(item.model_dump())


@router.get("/feedback/summary/{entity_type}/{entity_id}")
def recommendation_feedback_summary(entity_type: str, entity_id: str, organization_id: str):
    _require_demo()
    return feedback_store.summary(organization_id, entity_type, entity_id)


@router.get("/privacy/export/{entity_type}/{entity_id}")
def export_entity_data(entity_type: str, entity_id: str, organization_id: str):
    _require_demo()
    return store.export_entity(organization_id, entity_type, entity_id)


@router.delete("/privacy/entity/{entity_type}/{entity_id}")
def delete_entity_data(entity_type: str, entity_id: str, organization_id: str):
    _require_demo()
    removed_feedback = feedback_store.delete_entity(organization_id, entity_type, entity_id)
    removed = store.delete_entity(organization_id, entity_type, entity_id)
    return {**removed, "deleted_feedback_records": removed_feedback,
            "notice": "Deletion is limited to this local intelligence store; verify cloud replicas and backups separately."}
