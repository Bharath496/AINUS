from dataclasses import dataclass
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("AINUS_ENV", "production")
    event_interval_seconds: float = float(os.getenv("AINUS_EVENT_INTERVAL", "2"))
    max_feedback_records: int = int(os.getenv("AINUS_MAX_FEEDBACK", "5000"))
    database_path: str = os.getenv("AINUS_DATABASE_PATH", "data/ainus.sqlite3")
    max_csv_bytes: int = int(os.getenv("AINUS_MAX_CSV_BYTES", "10485760"))
    cloud_database_url: str = os.getenv("AINUS_CLOUD_DATABASE_URL", "")
    cloud_backup_database_url: str = os.getenv("AINUS_CLOUD_BACKUP_DATABASE_URL", "")
    oidc_issuer: str = os.getenv("AINUS_OIDC_ISSUER", "")
    oidc_audience: str = os.getenv("AINUS_OIDC_AUDIENCE", "")
    oidc_jwks_url: str = os.getenv("AINUS_OIDC_JWKS_URL", "")


settings = Settings()
