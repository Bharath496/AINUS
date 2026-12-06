from datetime import datetime, timezone

from ainus.intelligence import (
    BehaviourObservation, EntityProfileInput, IntelligenceStore, LearningAttempt,
)


def test_profiles_are_scoped_by_organization_and_entity(tmp_path):
    store = IntelligenceStore(tmp_path / "intel.sqlite3")
    profile = EntityProfileInput(
        organization_id="org-a", entity_type="individual", entity_id="person-1",
        display_name="Learner", attributes={"timezone": "Asia/Kolkata"},
    )
    saved = store.upsert_profile(profile)
    assert saved["entity_id"] == "person-1"
    assert store.get_profile("org-b", "individual", "person-1") is None


def test_personalized_anomaly_baseline_needs_history_and_detects_deviation(tmp_path):
    store = IntelligenceStore(tmp_path / "intel.sqlite3")
    for index in range(6):
        result = store.observe(BehaviourObservation(
            organization_id="org", entity_type="asset", entity_id="motor-1",
            domain="anomaly", observation_id=f"normal-{index}",
            observed_at=datetime(2026, 1, index + 1, tzinfo=timezone.utc),
            features={"vibration": 10.0 + (index % 2) * 0.1},
        ))
    assert result["feature_assessments"]["vibration"]["status"] == "scored"
    alert = store.observe(BehaviourObservation(
        organization_id="org", entity_type="asset", entity_id="motor-1",
        domain="anomaly", observation_id="spike",
        observed_at=datetime(2026, 1, 7, tzinfo=timezone.utc),
        features={"vibration": 30.0},
    ))
    assert alert["feature_assessments"]["vibration"]["anomalous"] is True


def test_duplicate_observation_is_idempotent(tmp_path):
    store = IntelligenceStore(tmp_path / "intel.sqlite3")
    item = BehaviourObservation(
        organization_id="org", entity_type="individual", entity_id="u1",
        domain="personal", observation_id="same", features={"activity": 2},
    )
    assert store.observe(item)["accepted"] is True
    duplicate = store.observe(item)
    assert duplicate["duplicate"] is True
    assert store.summary()["observations"] == 1


def test_learning_mastery_updates_and_returns_actionable_guidance(tmp_path):
    store = IntelligenceStore(tmp_path / "intel.sqlite3")
    result = store.record_learning_attempt(LearningAttempt(
        organization_id="org", learner_id="student-1", skill_id="algebra",
        correct=False, difficulty=0.5,
    ))
    assert result["attempts"] == 1
    assert result["level"] in {"needs_support", "developing", "strong"}
    assert result["recommendation"]
