from pydantic import BaseModel, Field

class SensorObservation(BaseModel):
    organization_id: str = Field(min_length=1, max_length=100)
    asset_id: str = Field(min_length=1, max_length=100)
    temperature: float = Field(ge=-50, le=500)
    vibration: float = Field(ge=0, le=100)
    pressure: float = Field(ge=0, le=1000)
    current: float = Field(ge=0, le=10000)
    operating_hours: float = Field(ge=0, le=1_000_000)
    user_id: str | None = Field(default=None, max_length=100)
    user_role: str = Field(default="operator", pattern="^(operator|technician|maintenance_manager|plant_manager)$")
    timestamp: str | None = None

class FeedbackRecord(BaseModel):
    organization_id: str
    asset_id: str
    observation_id: str
    outcome: str = Field(pattern="^(confirmed_issue|no_issue|maintenance_completed|unverified)$")
    notes: str = Field(default="", max_length=2000)
    reviewer_role: str = Field(default="operator", max_length=80)
