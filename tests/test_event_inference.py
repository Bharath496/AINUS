import pytest

from ainus.event_inference import event_to_observation
from ainus.event_schema import CanonicalSensorEvent


def make_event():
    return CanonicalSensorEvent(
        event_id="evt-infer-1",
        organization_id="org-a",
        site_id="site-a",
        asset_id="motor-a",
        source_id="gateway-a",
        observed_at="2026-01-01T00:00:00Z",
        measurements={
            "temperature_c": {"value": 300, "unit": "K", "quality": "good"},
            "vibration_mm_s": {"value": 0.001, "unit": "m/s", "quality": "good"},
            "pressure_bar": {"value": 500, "unit": "kPa", "quality": "good"},
            "current_a": {"value": 12000, "unit": "mA", "quality": "good"},
            "operating_hours": {"value": 3600, "unit": "s", "quality": "good"},
        },
    )


def test_canonical_event_is_converted_to_model_units():
    observation = event_to_observation(make_event(), user_role="technician")
    assert observation.temperature == pytest.approx(26.85)
    assert observation.vibration == pytest.approx(1.0)
    assert observation.pressure == pytest.approx(5.0)
    assert observation.current == pytest.approx(12.0)
    assert observation.operating_hours == pytest.approx(1.0)
    assert observation.user_role == "technician"


def test_inference_rejects_missing_channels_and_unknown_units():
    event = make_event()
    event.measurements.pop("pressure_bar")
    with pytest.raises(ValueError, match="pressure"):
        event_to_observation(event)

    event = make_event()
    event.measurements["temperature_c"] = {
        "value": 300, "unit": "unknown-unit", "quality": "good"
    }
    with pytest.raises(ValueError, match="Unsupported unit"):
        event_to_observation(event)
