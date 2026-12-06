"""Versioned, source-neutral industrial sensor event contract."""
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SensorMeasurement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float | None = Field(default=None, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=32)
    sensor_id: str | None = Field(default=None, max_length=128)
    quality: Literal["good", "uncertain", "bad", "stale", "missing"] = "good"

    @model_validator(mode="after")
    def validate_missing_value(self):
        if self.quality == "missing" and self.value is not None:
            raise ValueError("missing-quality measurements must have a null value")
        if self.quality != "missing" and self.value is None:
            raise ValueError("only missing-quality measurements may have a null value")
        return self


class CanonicalSensorEvent(BaseModel):
    """One timestamped observation envelope containing named measurements."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    event_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=128)
    organization_id: str = Field(min_length=1, max_length=100)
    site_id: str = Field(min_length=1, max_length=100)
    asset_id: str = Field(min_length=1, max_length=100)
    source_id: str = Field(min_length=1, max_length=128)
    source_protocol: str = Field(default="csv", min_length=1, max_length=40)
    source_event_id: str | None = Field(default=None, max_length=128)
    observed_at: datetime
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    sequence_number: int | None = Field(default=None, ge=0)
    quality: Literal["good", "uncertain", "bad", "stale", "missing"] = "good"
    measurements: dict[str, SensorMeasurement] = Field(min_length=1, max_length=256)
    operating_context: dict[str, str | float | int | bool] = Field(default_factory=dict)
    metadata: dict[str, str | float | int | bool] = Field(default_factory=dict)

    @field_validator("measurements")
    @classmethod
    def validate_measurement_names(cls, value):
        if any(not name.strip() or len(name) > 128 for name in value):
            raise ValueError("measurement names must contain 1 to 128 non-space characters")
        return value

    @field_validator("observed_at", "received_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone or UTC offset")
        return value.astimezone(timezone.utc)

    def model_feature_values(self) -> dict[str, float]:
        """Map known demo channels; never invent missing readings."""
        if self.quality != "good":
            return {}
        aliases = {
            "temperature": ("temperature", "temperature_c"),
            "vibration": ("vibration", "vibration_mm_s"),
            "pressure": ("pressure", "pressure_bar"),
            "current": ("current", "current_a"),
            "operating_hours": ("operating_hours",),
        }
        result = {}
        for feature, names in aliases.items():
            for name in names:
                measurement = self.measurements.get(name)
                if measurement and measurement.quality == "good" and measurement.value is not None:
                    result[feature] = measurement.value
                    break
        return result
