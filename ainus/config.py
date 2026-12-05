from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("AINUS_ENV", "demo")
    event_interval_seconds: float = float(os.getenv("AINUS_EVENT_INTERVAL", "2"))
    max_feedback_records: int = int(os.getenv("AINUS_MAX_FEEDBACK", "5000"))

settings = Settings()
