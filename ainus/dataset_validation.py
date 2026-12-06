"""Reproducible loaders and leakage-aware splits for public validation datasets.

This module reads user-downloaded source CSVs only. It never downloads data or
stores third-party datasets in the repository.
"""
from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Iterable


OULAD_REQUIRED = {
    "studentInfo.csv": {"code_module", "code_presentation", "id_student", "final_result"},
    "studentVle.csv": {"code_module", "code_presentation", "id_student", "date", "sum_click"},
}
HARTH_FEATURES = ("back_x", "back_y", "back_z", "thigh_x", "thigh_y", "thigh_z")


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_columns(path: Path, required: set[str]) -> None:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = required.difference(reader.fieldnames or ())
    if missing:
        raise ValueError(f"{path.name} is missing required columns: {', '.join(sorted(missing))}")


def load_oulad_examples(data_dir: str | Path, *, cutoff_day: int = 30) -> list[dict]:
    """Aggregate VLE behaviour through a fixed course day; predict final outcome.

    Only Fail/Withdrawn and Pass/Distinction are mapped to binary labels.
    Unknown outcomes are excluded. Demographics and post-cutoff events are
    deliberately excluded to reduce leakage and sensitive-feature exposure.
    """
    root = Path(data_dir)
    if cutoff_day < 0:
        raise ValueError("cutoff_day must be non-negative")
    info_path, vle_path = root / "studentInfo.csv", root / "studentVle.csv"
    for path, required in ((info_path, OULAD_REQUIRED["studentInfo.csv"]),
                           (vle_path, OULAD_REQUIRED["studentVle.csv"])):
        if not path.is_file():
            raise FileNotFoundError(path)
        _validate_columns(path, required)

    outcomes: dict[tuple[str, str, str], int] = {}
    with info_path.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            result = row["final_result"].strip().lower()
            if result not in {"fail", "withdrawn", "pass", "distinction"}:
                continue
            key = (row["code_module"], row["code_presentation"], row["id_student"])
            outcomes[key] = int(result in {"fail", "withdrawn"})

    clicks: dict[tuple[str, str, str], int] = defaultdict(int)
    active_days: dict[tuple[str, str, str], set[int]] = defaultdict(set)
    with vle_path.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            try:
                day, count = int(row["date"]), int(row["sum_click"])
            except (TypeError, ValueError) as error:
                raise ValueError("OULAD VLE date and sum_click must be integers") from error
            if day < 0 or count < 0:
                raise ValueError("OULAD VLE dates and click counts must be non-negative")
            if day > cutoff_day:
                continue
            key = (row["code_module"], row["code_presentation"], row["id_student"])
            if key in outcomes:
                clicks[key] += count
                if count > 0:
                    active_days[key].add(day)

    examples = []
    for key, label in sorted(outcomes.items()):
        total = clicks[key]
        examples.append({
            "group_id": key[2],
            "module": key[0],
            "presentation": key[1],
            "cutoff_day": cutoff_day,
            "features": {
                "clicks_to_cutoff": total,
                "active_days_to_cutoff": len(active_days[key]),
                "mean_clicks_per_active_day": total / max(1, len(active_days[key])),
            },
            "label": label,
        })
    if not examples:
        raise ValueError("No labelled OULAD examples found; check source files and cutoff day")
    return examples


def iter_harth_rows(files: Iterable[str | Path]):
    """Yield labelled sensor rows with subject IDs derived from S### filenames."""
    for raw_path in sorted((Path(item) for item in files), key=lambda item: item.name):
        subject = raw_path.stem
        if not subject.startswith("S") or not subject[1:].isdigit():
            raise ValueError(f"HARTH filename must use S### subject format: {raw_path.name}")
        _validate_columns(raw_path, {"timestamp", "label", *HARTH_FEATURES})
        with raw_path.open("r", encoding="utf-8-sig", newline="") as stream:
            for line_number, row in enumerate(csv.DictReader(stream), start=2):
                try:
                    features = {name: float(row[name]) for name in HARTH_FEATURES}
                    label = int(row["label"])
                except (TypeError, ValueError) as error:
                    raise ValueError(f"Invalid HARTH numeric value in {raw_path.name}:{line_number}") from error
                yield {
                    "group_id": subject,
                    "timestamp": row["timestamp"],
                    "features": features,
                    "label": label,
                }


def group_holdout_split(
    examples: list[dict], *, group_key: str = "group_id", test_fraction: float = 0.2,
) -> tuple[list[dict], list[dict]]:
    """Deterministic group-disjoint split; no group appears in both partitions."""
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between 0 and 1")
    groups = sorted({str(row[group_key]) for row in examples})
    if len(groups) < 2:
        raise ValueError("At least two distinct groups are required for group holdout")
    test_count = max(1, min(len(groups) - 1, round(len(groups) * test_fraction)))
    ordered = sorted(groups, key=lambda value: hashlib.sha256(value.encode()).hexdigest())
    test_groups = set(ordered[:test_count])
    train = [row for row in examples if str(row[group_key]) not in test_groups]
    test = [row for row in examples if str(row[group_key]) in test_groups]
    return train, test


def binary_classification_metrics(y_true: list[int], y_pred: list[int], y_score: list[float]) -> dict:
    """Compute transparent binary metrics without treating scores as calibrated probabilities."""
    if not y_true or len(y_true) != len(y_pred) or len(y_true) != len(y_score):
        raise ValueError("y_true, y_pred and y_score must have equal non-zero lengths")
    if any(value not in (0, 1) for value in y_true + y_pred):
        raise ValueError("Binary labels and predictions must be 0 or 1")
    if any(not 0 <= score <= 1 for score in y_score):
        raise ValueError("Scores must be in [0, 1]")
    tp = sum(t == 1 and p == 1 for t, p in zip(y_true, y_pred))
    tn = sum(t == 0 and p == 0 for t, p in zip(y_true, y_pred))
    fp = sum(t == 0 and p == 1 for t, p in zip(y_true, y_pred))
    fn = sum(t == 1 and p == 0 for t, p in zip(y_true, y_pred))
    recall_pos = tp / max(1, tp + fn)
    recall_neg = tn / max(1, tn + fp)
    precision = tp / max(1, tp + fp)
    return {
        "n": len(y_true), "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "accuracy": (tp + tn) / len(y_true),
        "balanced_accuracy": (recall_pos + recall_neg) / 2,
        "precision": precision, "recall": recall_pos,
        "f1": 2 * precision * recall_pos / max(1e-12, precision + recall_pos),
        "brier_score": sum((score - truth) ** 2 for truth, score in zip(y_true, y_score)) / len(y_true),
        "score_notice": "Brier score is meaningful as a calibration metric only when y_score represents calibrated probabilities.",
    }
