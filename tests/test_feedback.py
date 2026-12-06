from ainus.feedback import FeedbackStore


def test_feedback_persists_as_review_signal_not_ground_truth(tmp_path):
    store = FeedbackStore(tmp_path / "ainus.sqlite3")
    item = {
        "organization_id": "org-1", "entity_type": "learner",
        "entity_id": "student-1", "recommendation_code": "guided_practice",
        "outcome": "not_helpful", "reviewer_id": "teacher-1",
        "notes": "Prerequisite lesson was already completed.",
    }
    result = store.record(item)
    assert result["feedback_id"] > 0
    assert result["used_as_training_label"] is False
    summary = store.summary("org-1", "learner", "student-1")
    assert summary["not_helpful"] == 1
    assert summary["feedback_is_not_ground_truth"] is True


def test_feedback_deletion_is_scoped_to_entity_and_organization(tmp_path):
    store = FeedbackStore(tmp_path / "ainus.sqlite3")
    base = {
        "organization_id": "org-1", "entity_type": "asset",
        "entity_id": "motor-1", "recommendation_code": "inspect",
        "outcome": "helpful", "reviewer_id": "tech-1",
    }
    store.record(base)
    other = {**base, "organization_id": "org-2"}
    store.record(other)
    assert store.delete_entity("org-1", "asset", "motor-1") == 1
    assert store.summary("org-1", "asset", "motor-1")["helpful"] == 0
    assert store.summary("org-2", "asset", "motor-1")["helpful"] == 1
