from ainus.recommendation_store import RecommendationStore


def test_recommendation_lineage_is_versioned_and_idempotent(tmp_path):
    store = RecommendationStore(tmp_path / "ainus.sqlite3")
    result = {"recommendations": [{"code": "inspect", "evidence": ["vibration: 4.2"]}]}
    first = store.save("org", "asset", "motor-1", "anomaly", "obs-1", "reasoner-v1", result)
    duplicate = store.save("org", "asset", "motor-1", "anomaly", "obs-1", "reasoner-v1", result)
    other_version = store.save("org", "asset", "motor-1", "anomaly", "obs-1", "reasoner-v2", result)
    assert first["duplicate"] is False
    assert duplicate["duplicate"] is True
    assert other_version["duplicate"] is False
    assert len(store.list_runs("org", "asset", "motor-1")) == 2
    assert store.list_runs("other-org", "asset", "motor-1") == []
