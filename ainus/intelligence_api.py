"""Demo-only API routes for AINUS's shared four-domain intelligence layer."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .config import settings
from .audit import AuditStore
from .auth import require_api_access
from .resource_access import require_entity_access
from .reasoning import build_recommendations
from .risk import assess_early_risk
from .learning import build_learning_path
from .feedback import FeedbackStore
from .consent import ConsentStore
from .knowledge_graph import GraphEdgeInput, KnowledgeGraphStore
from .recommendation_store import RecommendationStore
from .intelligence import (
    BehaviourObservation, EntityProfileInput, IntelligenceStore, LearningAttempt,
)

router = APIRouter(prefix="/api/intelligence", tags=["unified-intelligence"])
store = IntelligenceStore(settings.database_path)
feedback_store = FeedbackStore(settings.database_path)
consent_store = ConsentStore(settings.database_path)
graph_store = KnowledgeGraphStore(settings.database_path)
recommendation_store = RecommendationStore(settings.database_path)
audit_store = AuditStore(settings.database_path)


class ConsentReceiptInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    entity_type: str = Field(pattern="^(individual|learner)$")
    entity_id: str = Field(min_length=1, max_length=128)
    purpose: str = Field(pattern="^(personalization|risk_assessment|learning_analytics)$")
    policy_version: str = Field(min_length=1, max_length=40)
    granted: bool
    recorded_by: str = Field(min_length=1, max_length=128)

class RecommendationFeedbackInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    entity_type: str
    entity_id: str = Field(min_length=1, max_length=128)
    recommendation_code: str = Field(min_length=1, max_length=100)
    outcome: str = Field(pattern="^(helpful|not_helpful|not_applicable)$")
    reviewer_id: str = Field(min_length=1, max_length=128)
    notes: str = Field(default="", max_length=1000)


def _require_profile_consent(item: EntityProfileInput) -> None:
    if item.entity_type == "individual":
        purpose = "personalization"
    elif item.entity_type == "learner":
        purpose = "learning_analytics"
    else:
        return
    if not consent_store.is_granted(item.organization_id, item.entity_type, item.entity_id, purpose):
        raise HTTPException(status_code=403, detail=f"Current consent is required for purpose: {purpose}.")

def _require_learning_consent(item: LearningAttempt) -> None:
    if not consent_store.is_granted(item.organization_id, "learner", item.learner_id, "learning_analytics"):
        raise HTTPException(status_code=403, detail="Current consent is required for purpose: learning_analytics.")

def _require_personal_data_consent(item: BehaviourObservation) -> None:
    if item.entity_type not in {"individual", "learner"}:
        return
    purpose = "learning_analytics" if item.entity_type == "learner" else "personalization"
    if item.domain == "risk":
        purpose = "risk_assessment"
    if not consent_store.is_granted(item.organization_id, item.entity_type, item.entity_id, purpose):
        raise HTTPException(status_code=403, detail=f"Current consent is required for purpose: {purpose}.")

def _require_demo(*roles: str) -> None:
    require_api_access(tuple(roles))


def _require_entity(item_org: str, entity_type: str, entity_id: str, *roles: str) -> None:
    require_entity_access(item_org, entity_type, entity_id,
                          database_path=settings.database_path, allow_roles=tuple(roles))


def _record_domain_audit(action: str, organization_id: str, resource: str) -> None:
    identity = require_api_access()
    audit_store.record(
        action=action, resource=resource, outcome="success", status_code=200,
        organization_id=organization_id,
        actor_subject=identity.subject if identity else None,
        actor_roles=identity.roles if identity else (),
    )


@router.get("/audit/events")
def audit_events(limit: int = 100):
    identity = require_api_access(("org_admin", "platform_admin"))
    if identity is None:
        raise HTTPException(status_code=401, detail="Verified identity is required.")
    return {"organization_id": identity.organization_id,
            "events": audit_store.list_events(identity.organization_id, limit)}


@router.get("/summary")
def intelligence_summary(organization_id: str | None = None):
    identity = require_api_access()
    scoped_org = identity.organization_id if identity else organization_id
    return {
        **store.summary(scoped_org),
        "domains": ["personalized_intelligence", "early_risk_detection",
                    "adaptive_learning", "personalized_anomaly_detection"],
        "entity_types": ["individual", "learner", "asset", "organization"],
        "mode": "experimental_demo",
        "relationship_edges": graph_store.count_edges(scoped_org),
    }


@router.post("/profiles")
def create_or_update_profile(item: EntityProfileInput):
    _require_demo("org_admin", "platform_admin", "educator")
    _require_profile_consent(item)
    return store.upsert_profile(item)


@router.get("/profiles/{entity_type}/{entity_id}")
def get_profile(entity_type: str, entity_id: str, organization_id: str):
    _require_entity(organization_id, entity_type, entity_id, "educator", "operator", "technician")
    if entity_type in {"individual", "learner"}:
        purpose = "personalization" if entity_type == "individual" else "learning_analytics"
        if not consent_store.is_granted(organization_id, entity_type, entity_id, purpose):
            raise HTTPException(status_code=403, detail=f"Current consent is required for purpose: {purpose}.")
    result = store.get_profile(organization_id, entity_type, entity_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Intelligence profile not found.")
    return result


@router.post("/observations")
def record_observation(item: BehaviourObservation):
    require_api_access(("org_admin", "platform_admin", "operator", "technician", "educator", "learner_self", "individual_self"))
    _require_entity(item.organization_id, item.entity_type, item.entity_id,
                    "operator", "technician", "educator")
    _require_personal_data_consent(item)
    return store.observe(item)


@router.post("/learning/attempts")
def record_learning_attempt(item: LearningAttempt):
    require_api_access(("org_admin", "platform_admin", "educator", "learner_self"))
    _require_entity(item.organization_id, "learner", item.learner_id, "educator")
    _require_learning_consent(item)
    result = store.record_learning_attempt(item)
    _record_domain_audit("LEARNING_ATTEMPT", item.organization_id,
                         f"learner/{item.learner_id}/skill/{item.skill_id}")
    return result


@router.post("/assess")
def assess_entity(item: BehaviourObservation):
    _require_demo("org_admin", "platform_admin", "operator", "technician", "educator")
    _require_entity(item.organization_id, item.entity_type, item.entity_id,
                    "operator", "technician", "educator")
    _require_personal_data_consent(item)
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
    lineage = recommendation_store.save(
        item.organization_id, item.entity_type, item.entity_id, item.domain,
        item.observation_id, recommendations["engine_version"],
        {"early_risk": risk, "recommendation_engine": recommendations},
    )
    return {
        "observation": observation,
        "early_risk": risk,
        "recommendation_engine": recommendations,
        "recommendation_lineage": {
            "recommendation_run_id": lineage["recommendation_run_id"],
            "engine_version": recommendations["engine_version"],
            "duplicate": lineage["duplicate"],
        },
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
    require_api_access(("org_admin", "platform_admin", "educator", "learner_self", "guardian"))
    _require_learning_consent(
        LearningAttempt(organization_id=item.organization_id, learner_id=item.learner_id,
                       skill_id="path-access", correct=False)
    )
    _require_entity(item.organization_id, "learner", item.learner_id, "educator")
    mastery = store.learner_mastery(item.organization_id, item.learner_id)
    try:
        result = build_learning_path(
            item.curriculum, mastery, target_skill=item.target_skill
        )
        _record_domain_audit("LEARNING_PATH", item.organization_id,
                             f"learner/{item.learner_id}")
        return result
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/feedback")
def record_recommendation_feedback(item: RecommendationFeedbackInput):
    _require_demo("org_admin", "platform_admin", "operator", "technician", "educator")
    _require_entity(item.organization_id, item.entity_type, item.entity_id,
                    "operator", "technician", "educator")
    result = feedback_store.record(item.model_dump())
    _record_domain_audit("FEEDBACK", item.organization_id,
                         f"{item.entity_type}/{item.entity_id}/{item.recommendation_code}")
    return result


@router.get("/feedback/summary/{entity_type}/{entity_id}")
def recommendation_feedback_summary(entity_type: str, entity_id: str, organization_id: str):
    _require_demo("org_admin", "platform_admin", "technician", "educator")
    _require_entity(organization_id, entity_type, entity_id, "technician", "educator")
    return feedback_store.summary(organization_id, entity_type, entity_id)


@router.get("/privacy/export/{entity_type}/{entity_id}")
def export_entity_data(entity_type: str, entity_id: str, organization_id: str):
    _require_entity(organization_id, entity_type, entity_id)
    result = {**store.export_entity(organization_id, entity_type, entity_id), "feedback": feedback_store.export_entity(organization_id, entity_type, entity_id), "relationships": graph_store.neighborhood(organization_id, entity_type, entity_id), "recommendation_history": recommendation_store.list_runs(organization_id, entity_type, entity_id)}
    _record_domain_audit("PRIVACY_EXPORT", organization_id, f"{entity_type}/{entity_id}")
    return result


@router.delete("/privacy/entity/{entity_type}/{entity_id}")
def delete_entity_data(entity_type: str, entity_id: str, organization_id: str):
    if entity_type == "asset":
        _require_demo("org_admin", "platform_admin")
    else:
        _require_entity(organization_id, entity_type, entity_id)
    removed_feedback = feedback_store.delete_entity(organization_id, entity_type, entity_id)
    removed_consent = consent_store.delete_entity(organization_id, entity_type, entity_id)
    removed_edges = graph_store.delete_entity(organization_id, entity_type, entity_id)
    removed_recommendations = recommendation_store.delete_entity(organization_id, entity_type, entity_id)
    removed = store.delete_entity(organization_id, entity_type, entity_id)
    _record_domain_audit("PRIVACY_DELETE", organization_id, f"{entity_type}/{entity_id}")
    return {**removed, "deleted_feedback_records": removed_feedback, "deleted_consent_receipts": removed_consent, "deleted_relationships": removed_edges, "deleted_recommendation_runs": removed_recommendations,
            "notice": "Deletion is limited to this local intelligence store; verify cloud replicas and backups separately."}

@router.post("/consent")
def record_consent(item: ConsentReceiptInput):
    identity = require_api_access(("org_admin", "platform_admin", "educator", "guardian"))
    _require_entity(item.organization_id, item.entity_type, item.entity_id,
                    "educator" if item.entity_type == "learner" else "operator")
    payload = item.model_dump()
    if identity is not None:
        payload["recorded_by"] = identity.subject
    result = consent_store.record(payload)
    _record_domain_audit("CONSENT_GRANT" if item.granted else "CONSENT_WITHDRAW",
                         item.organization_id,
                         f"{item.entity_type}/{item.entity_id}/{item.purpose}")
    return result


@router.get("/consent/{entity_type}/{entity_id}")
def consent_status(entity_type: str, entity_id: str, organization_id: str, purpose: str):
    _require_demo("org_admin", "platform_admin", "educator")
    granted = consent_store.is_granted(organization_id, entity_type, entity_id, purpose)
    return {"entity_type": entity_type, "entity_id": entity_id, "purpose": purpose, "granted": granted}


@router.post("/graph/edges")
def add_relationship(item: GraphEdgeInput):
    _require_demo("org_admin", "platform_admin")
    try:
        return graph_store.add_edge(item)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/graph/neighborhood/{entity_type}/{entity_id}")
def entity_neighborhood(entity_type: str, entity_id: str, organization_id: str, limit: int = 100):
    _require_demo("org_admin", "platform_admin", "operator", "technician", "educator")
    _require_entity(organization_id, entity_type, entity_id, "operator", "technician", "educator")
    return {"organization_id": organization_id, "entity_type": entity_type,
            "entity_id": entity_id,
            "relationships": graph_store.neighborhood(organization_id, entity_type, entity_id, limit)}

@router.get("/recommendations/history/{entity_type}/{entity_id}")
def recommendation_history(entity_type: str, entity_id: str, organization_id: str, limit: int = 50):
    _require_demo("org_admin", "platform_admin", "operator", "technician", "educator")
    _require_entity(organization_id, entity_type, entity_id, "operator", "technician", "educator")
    return {"organization_id": organization_id, "runs": recommendation_store.list_runs(organization_id, entity_type, entity_id, limit)}
