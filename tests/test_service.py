from ainus.schemas import SensorObservation
from ainus.service import AINUSService

def sample(asset="test-asset",role="operator"):
    return SensorObservation(organization_id="test-org",asset_id=asset,temperature=65,
        vibration=.3,pressure=5.4,current=10.5,operating_hours=100,user_role=role)

def test_prediction_contract_and_human_review():
    result=AINUSService().predict(sample())
    assert 0<=result["anomaly_score"]<=1
    assert 0<=result["fault_probability"]<=1
    assert result["risk_level"] in {"low","moderate","high"}
    assert result["requires_human_review"] is True
    assert "not calibrated" in result["confidence_note"]

def test_asset_baselines_are_isolated():
    service=AINUSService()
    service.predict(sample("asset-a")); service.predict(sample("asset-a"))
    assert service.profiles.context("test-org","asset-a")["baseline_observations"]==2
    assert service.profiles.context("test-org","asset-b")["baseline_observations"]==0

def test_recommendations_are_role_personalized():
    service=AINUSService()
    operator=service.predict(sample("asset-role","operator"))
    manager=service.predict(sample("asset-role","maintenance_manager"))
    assert operator["personalization"]["user_context"]["role"]=="operator"
    assert manager["personalization"]["user_context"]["role"]=="maintenance_manager"
    assert any("Operator view" in action for action in operator["recommended_actions"])
    assert any("Maintenance manager view" in action for action in manager["recommended_actions"])
