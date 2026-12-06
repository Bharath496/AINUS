"""Strict, unit-aware adapter from canonical events to the current ML model."""
from .event_schema import CanonicalSensorEvent
from .schemas import SensorObservation

CHANNELS = {
    "temperature": {
        "names": ("temperature", "temperature_c"),
        "units": {
            "Cel": lambda value: value,
            "degC": lambda value: value,
            "°C": lambda value: value,
            "K": lambda value: value - 273.15,
        },
    },
    "vibration": {
        "names": ("vibration", "vibration_mm_s"),
        "units": {
            "mm/s": lambda value: value,
            "m/s": lambda value: value * 1000,
        },
    },
    "pressure": {
        "names": ("pressure", "pressure_bar"),
        "units": {
            "bar": lambda value: value,
            "kPa": lambda value: value / 100,
            "Pa": lambda value: value / 100000,
            "psi": lambda value: value * 0.0689475729,
        },
    },
    "current": {
        "names": ("current", "current_a"),
        "units": {
            "A": lambda value: value,
            "mA": lambda value: value / 1000,
        },
    },
    "operating_hours": {
        "names": ("operating_hours",),
        "units": {
            "h": lambda value: value,
            "min": lambda value: value / 60,
            "s": lambda value: value / 3600,
        },
    },
}


def event_to_observation(
    event: CanonicalSensorEvent,
    user_role: str = "operator",
    user_id: str | None = None,
) -> SensorObservation:
    if event.quality != "good":
        raise ValueError("Event-level quality must be good before inference")
    features = {}
    missing = []
    for feature, specification in CHANNELS.items():
        measurement = next(
            (event.measurements[name] for name in specification["names"]
             if name in event.measurements),
            None,
        )
        if measurement is None:
            missing.append(feature)
            continue
        if measurement.quality != "good" or measurement.value is None:
            missing.append(feature)
            continue
        converter = specification["units"].get(measurement.unit)
        if converter is None:
            raise ValueError(
                f"Unsupported unit {measurement.unit!r} for {feature}; "
                "configure an explicit unit mapping before inference"
            )
        features[feature] = converter(float(measurement.value))
    if missing:
        raise ValueError(
            "Event is not inference-ready; missing good-quality channels: "
            + ", ".join(missing)
        )
    return SensorObservation(
        organization_id=event.organization_id,
        asset_id=event.asset_id,
        timestamp=event.observed_at.isoformat(),
        user_role=user_role,
        user_id=user_id,
        **features,
    )
