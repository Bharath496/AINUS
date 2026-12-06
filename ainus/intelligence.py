"""Shared multi-domain intelligence primitives for AINUS.

This module deliberately separates entity profiles and behavioural observations
from industrial sensor-specific inference. It provides explainable, per-entity
baselines and learner mastery updates; it is a research/demo foundation, not a
validated clinical, educational or safety decision system.
"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


EntityType = Literal["individual", "learner", "asset", "organization"]
Domain = Literal["personal", "risk", "learning", "anomaly"]


class EntityProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    entity_type: EntityType
    entity_id: str = Field(min_length=1, max_length=128)
    display_name: str = Field(default="", max_length=160)
    attributes: dict[str, str | float | int | bool] = Field(default_factory=dict)


class BehaviourObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    entity_type: EntityType
    entity_id: str = Field(min_length=1, max_length=128)
    domain: Domain
    observation_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=128)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    features: dict[str, float] = Field(min_length=1, max_length=128)
    context: dict[str, str | float | int | bool] = Field(default_factory=dict)

    @field_validator("observed_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must include a timezone or UTC offset")
        return value.astimezone(timezone.utc)

    @field_validator("features")
    @classmethod
    def validate_features(cls, value: dict[str, float]) -> dict[str, float]:
        for name, number in value.items():
            if not name.strip() or len(name) > 128 or not math.isfinite(number):
                raise ValueError("feature names must be non-empty and values finite")
        return value


class LearningAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    learner_id: str = Field(min_length=1, max_length=128)
    skill_id: str = Field(min_length=1, max_length=128)
    correct: bool
    difficulty: float = Field(default=0.5, ge=0, le=1)
    duration_seconds: float | None = Field(default=None, gt=0, le=86400)


class IntelligenceStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS intelligence_profiles (
                organization_id TEXT NOT NULL, entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL, display_name TEXT NOT NULL,
                attributes_json TEXT NOT NULL, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (organization_id, entity_type, entity_id)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS intelligence_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id TEXT NOT NULL, entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL, domain TEXT NOT NULL,
                observation_id TEXT NOT NULL, observed_at TEXT NOT NULL,
                features_json TEXT NOT NULL, context_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (organization_id, entity_type, entity_id, observation_id)
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_intel_obs_entity_time
                ON intelligence_observations
                (organization_id, entity_type, entity_id, domain, observed_at)""")
            db.execute("""CREATE TABLE IF NOT EXISTS learner_mastery (
                organization_id TEXT NOT NULL, learner_id TEXT NOT NULL,
                skill_id TEXT NOT NULL, attempts INTEGER NOT NULL,
                correct_count INTEGER NOT NULL, mastery REAL NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (organization_id, learner_id, skill_id)
            )""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        return db

    @contextmanager
    def _connection(self):
        db = self._connect()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def upsert_profile(self, item: EntityProfileInput) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        attrs = json.dumps(item.attributes, sort_keys=True, separators=(",", ":"))
        with self._connection() as db:
            db.execute("""INSERT INTO intelligence_profiles
                (organization_id, entity_type, entity_id, display_name,
                 attributes_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(organization_id, entity_type, entity_id) DO UPDATE SET
                display_name=excluded.display_name,
                attributes_json=excluded.attributes_json,
                updated_at=excluded.updated_at""",
                (item.organization_id, item.entity_type, item.entity_id,
                 item.display_name, attrs, now, now))
        return self.get_profile(item.organization_id, item.entity_type, item.entity_id)

    def get_profile(self, organization_id: str, entity_type: str, entity_id: str) -> dict | None:
        with self._connection() as db:
            row = db.execute("""SELECT * FROM intelligence_profiles
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id)).fetchone()
            if row is None:
                return None
            counts = db.execute("""SELECT domain, COUNT(*) AS total
                FROM intelligence_observations WHERE organization_id=?
                AND entity_type=? AND entity_id=? GROUP BY domain""",
                (organization_id, entity_type, entity_id)).fetchall()
        return {
            "organization_id": row["organization_id"], "entity_type": row["entity_type"],
            "entity_id": row["entity_id"], "display_name": row["display_name"],
            "attributes": json.loads(row["attributes_json"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "observation_counts": {r["domain"]: int(r["total"]) for r in counts},
        }

    def observe(self, item: BehaviourObservation) -> dict:
        features = json.dumps(item.features, sort_keys=True, separators=(",", ":"))
        context = json.dumps(item.context, sort_keys=True, separators=(",", ":"))
        with self._connection() as db:
            cursor = db.execute("""INSERT OR IGNORE INTO intelligence_observations
                (organization_id, entity_type, entity_id, domain, observation_id,
                 observed_at, features_json, context_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (item.organization_id, item.entity_type, item.entity_id, item.domain,
                 item.observation_id, item.observed_at.isoformat(), features, context))
            inserted = cursor.rowcount == 1
            rows = db.execute("""SELECT features_json FROM intelligence_observations
                WHERE organization_id=? AND entity_type=? AND entity_id=? AND domain=?
                  AND observation_id != ?
                ORDER BY observed_at DESC, id DESC LIMIT 100""",
                (item.organization_id, item.entity_type, item.entity_id, item.domain,
                 item.observation_id)).fetchall()
        baseline: dict[str, list[float]] = {}
        for row in reversed(rows):
            for name, value in json.loads(row["features_json"]).items():
                baseline.setdefault(name, []).append(float(value))
        scores = {}
        for name, value in item.features.items():
            history = baseline.get(name, [])
            if len(history) < 5:
                scores[name] = {"status": "learning_baseline", "samples": len(history)}
                continue
            center = median(history)
            deviations = [abs(x - center) for x in history]
            mad = median(deviations)
            scale = 1.4826 * mad
            if scale < 1e-9 and max(history) > min(history):
                # MAD can be zero for quantized or alternating signals; use
                # a robust range fallback rather than misclassifying variation
                # as a perfectly constant baseline.
                scale = (max(history) - min(history)) / 1.349
            if scale < 1e-9:
                scores[name] = {
                    "status": "constant_baseline",
                    "samples": len(history),
                    "deviation": round(abs(value - center), 6),
                    "anomalous": abs(value - center) > 1e-9,
                }
            else:
                robust_z = (value - center) / scale
                scores[name] = {
                    "status": "scored", "samples": len(history),
                    "baseline_median": round(center, 6),
                    "robust_z": round(robust_z, 4),
                    "anomalous": abs(robust_z) >= 3.5,
                }
        return {
            "accepted": inserted, "duplicate": not inserted,
            "observation_id": item.observation_id, "entity_type": item.entity_type,
            "domain": item.domain, "feature_assessments": scores,
            "baseline_note": "Personalized baseline uses prior observations for this entity and domain; fewer than five samples are insufficient for scoring.",
        }


    def recent_observations(
        self, organization_id: str, entity_type: str, entity_id: str,
        domain: str, limit: int = 100,
    ) -> list[dict]:
        bounded_limit = max(1, min(limit, 500))
        with self._connection() as db:
            rows = db.execute("""SELECT observation_id, observed_at, features_json, context_json
                FROM intelligence_observations WHERE organization_id=? AND entity_type=?
                AND entity_id=? AND domain=? ORDER BY observed_at DESC, id DESC LIMIT ?""",
                (organization_id, entity_type, entity_id, domain, bounded_limit)).fetchall()
        return [
            {"observation_id": row["observation_id"], "observed_at": row["observed_at"],
             "features": json.loads(row["features_json"]), "context": json.loads(row["context_json"])}
            for row in reversed(rows)
        ]

    def record_learning_attempt(self, item: LearningAttempt) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as db:
            row = db.execute("""SELECT attempts, correct_count, mastery
                FROM learner_mastery WHERE organization_id=? AND learner_id=? AND skill_id=?""",
                (item.organization_id, item.learner_id, item.skill_id)).fetchone()
            attempts = int(row["attempts"]) if row else 0
            correct_count = int(row["correct_count"]) if row else 0
            prior = float(row["mastery"]) if row else 0.5
            # Small, bounded EMA update; difficulty affects learning signal but
            # this is a heuristic until calibrated against real learning outcomes.
            target = (1.0 if item.correct else 0.0) * (0.75 + 0.25 * item.difficulty)
            alpha = min(0.35, 2.0 / (attempts + 2.0))
            mastery = max(0.0, min(1.0, prior * (1 - alpha) + target * alpha))
            attempts += 1
            correct_count += int(item.correct)
            db.execute("""INSERT INTO learner_mastery
                (organization_id, learner_id, skill_id, attempts, correct_count, mastery, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(organization_id, learner_id, skill_id) DO UPDATE SET
                attempts=excluded.attempts, correct_count=excluded.correct_count,
                mastery=excluded.mastery, updated_at=excluded.updated_at""",
                (item.organization_id, item.learner_id, item.skill_id, attempts,
                 correct_count, mastery, now))
        level = "needs_support" if mastery < 0.45 else "developing" if mastery < 0.75 else "strong"
        return {
            "learner_id": item.learner_id, "skill_id": item.skill_id,
            "attempts": attempts, "correct_count": correct_count,
            "mastery_estimate": round(mastery, 4), "level": level,
            "recommendation": (
                "Revisit prerequisite concepts with guided practice." if level == "needs_support"
                else "Continue with mixed practice and gradually increase difficulty." if level == "developing"
                else "Introduce a more challenging application task."
            ),
            "note": "Heuristic mastery estimate; not a validated assessment of ability.",
        }


    def learner_mastery(self, organization_id: str, learner_id: str) -> dict[str, float]:
        with self._connection() as db:
            rows = db.execute("""SELECT skill_id, mastery FROM learner_mastery
                WHERE organization_id=? AND learner_id=?""",
                (organization_id, learner_id)).fetchall()
        return {row["skill_id"]: float(row["mastery"]) for row in rows}

    def delete_entity(self, organization_id: str, entity_type: str, entity_id: str) -> dict:
        with self._connection() as db:
            observations = db.execute("""DELETE FROM intelligence_observations
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id)).rowcount
            profiles = db.execute("""DELETE FROM intelligence_profiles
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id)).rowcount
            mastery = 0
            if entity_type == "learner":
                mastery = db.execute("""DELETE FROM learner_mastery
                    WHERE organization_id=? AND learner_id=?""",
                    (organization_id, entity_id)).rowcount
        return {"deleted_profiles": profiles, "deleted_observations": observations,
                "deleted_mastery_records": mastery}

    def export_entity(self, organization_id: str, entity_type: str, entity_id: str) -> dict:
        profile = self.get_profile(organization_id, entity_type, entity_id)
        observations = []
        for domain in ("personal", "risk", "learning", "anomaly"):
            observations.extend(self.recent_observations(
                organization_id, entity_type, entity_id, domain, 500
            ))
        return {"profile": profile, "observations": observations}
    def summary(self, organization_id: str | None = None) -> dict:
        with self._connection() as db:
            if organization_id:
                profiles = db.execute("SELECT COUNT(*) AS n FROM intelligence_profiles WHERE organization_id=?", (organization_id,)).fetchone()["n"]
                observations = db.execute("SELECT COUNT(*) AS n FROM intelligence_observations WHERE organization_id=?", (organization_id,)).fetchone()["n"]
                skills = db.execute("SELECT COUNT(*) AS n FROM learner_mastery WHERE organization_id=?", (organization_id,)).fetchone()["n"]
            else:
                profiles = db.execute("SELECT COUNT(*) AS n FROM intelligence_profiles").fetchone()["n"]
                observations = db.execute("SELECT COUNT(*) AS n FROM intelligence_observations").fetchone()["n"]
                skills = db.execute("SELECT COUNT(*) AS n FROM learner_mastery").fetchone()["n"]
        return {"profiles": int(profiles), "observations": int(observations), "learner_skill_records": int(skills)}
