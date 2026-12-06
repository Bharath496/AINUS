import pytest

from ainus.learning import build_learning_path


def test_path_respects_prerequisites_and_personalizes_next_step():
    curriculum = [
        {"skill_id": "fractions", "title": "Fractions", "prerequisites": []},
        {"skill_id": "ratios", "title": "Ratios", "prerequisites": ["fractions"]},
        {"skill_id": "rates", "title": "Rates", "prerequisites": ["ratios"]},
    ]
    result = build_learning_path(
        curriculum, {"fractions": 0.9, "ratios": 0.3}, target_skill="rates"
    )
    assert [item["skill_id"] for item in result["path"]] == ["fractions", "ratios", "rates"]
    assert result["recommended_next_skill"] == "ratios"
    assert result["path"][2]["status"] == "blocked_by_prerequisite"


def test_path_rejects_cycles_and_unknown_prerequisites():
    with pytest.raises(ValueError, match="cycle"):
        build_learning_path([
            {"skill_id": "a", "prerequisites": ["b"]},
            {"skill_id": "b", "prerequisites": ["a"]},
        ], {})
    with pytest.raises(ValueError, match="Unknown prerequisite"):
        build_learning_path([{"skill_id": "a", "prerequisites": ["missing"]}], {})
