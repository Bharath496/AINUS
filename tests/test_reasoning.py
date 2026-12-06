from ainus.reasoning import build_recommendations
from ainus.risk import assess_early_risk


def test_reasoning_explains_anomaly_with_evidence():
    result = build_recommendations(
        entity_type="asset", domain="anomaly",
        assessments={"vibration": {"anomalous": True, "robust_z": 5.2}},
    )
    item = result["recommendations"][0]
    assert item["code"] == "investigate_deviation"
    assert "vibration" in item["evidence"][0]
    assert item["human_review_required"] is True


def test_reasoning_does_not_auto_learn_from_feedback():
    result = build_recommendations(
        entity_type="learner", domain="learning",
        assessments={}, context={"mastery_estimate": 0.3},
        feedback={"positive_count": 0, "negative_count": 2},
    )
    assert result["feedback_used_as_training_label"] is False
    assert {item["code"] for item in result["recommendations"]} >= {
        "guided_practice", "review_previous_guidance"
    }


def test_early_risk_requires_history():
    result = assess_early_risk([{"x": 1.0}] * 4, {"x": 8.0})
    assert result["status"] == "insufficient_history"
    assert result["risk_score"] is None


def test_early_risk_detects_large_deviation_without_claiming_probability():
    history = [{"x": 10.0 + (i % 2) * 0.1} for i in range(12)]
    result = assess_early_risk(history, {"x": 20.0})
    assert result["status"] == "screened"
    assert result["risk_band"] == "elevated"
    assert "not a failure probability" in result["notice"]


def test_early_risk_includes_non_causal_counterfactual_explanation():
    history = [{"x": 1.0 + (i % 2) * 0.1, "y": 2.0 + (i % 2) * 0.1} for i in range(12)]
    result = assess_early_risk(history, {"x": 9.0, "y": 2.0})
    scenario = result["counterfactual_scenarios"][0]
    assert scenario["feature"] == "x"
    assert scenario["causal_claim"] is False
    assert scenario["score_reduction"] > 0
