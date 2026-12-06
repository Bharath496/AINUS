from ainus.consent import ConsentStore


def test_latest_consent_receipt_controls_processing_and_can_be_withdrawn(tmp_path):
    store = ConsentStore(tmp_path / "ainus.sqlite3")
    receipt = {
        "organization_id": "org-1", "entity_type": "individual",
        "entity_id": "person-1", "purpose": "personalization",
        "policy_version": "2026-12", "granted": True, "recorded_by": "person-1",
    }
    store.record(receipt)
    assert store.is_granted("org-1", "individual", "person-1", "personalization") is True
    store.record({**receipt, "granted": False})
    assert store.is_granted("org-1", "individual", "person-1", "personalization") is False


def test_consent_is_scoped_by_organization_and_purpose(tmp_path):
    store = ConsentStore(tmp_path / "ainus.sqlite3")
    store.record({
        "organization_id": "org-1", "entity_type": "learner", "entity_id": "student-1",
        "purpose": "learning_analytics", "policy_version": "v1",
        "granted": True, "recorded_by": "guardian-1",
    })
    assert store.is_granted("org-2", "learner", "student-1", "learning_analytics") is False
    assert store.is_granted("org-1", "learner", "student-1", "risk_assessment") is False
