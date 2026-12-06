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



def load_harth_examples(
    files: Iterable[str | Path], *, sample_every: int = 100,
) -> list[dict]:
    """Deterministically thin 50 Hz HARTH streams while retaining subject groups."""
    if sample_every < 1:
        raise ValueError("sample_every must be at least 1")
    selected = []
    counters: dict[str, int] = defaultdict(int)
    for row in iter_harth_rows(files):
        subject = row["group_id"]
        index = counters[subject]
        counters[subject] += 1
        if index % sample_every == 0:
            selected.append(row)
    if not selected:
        raise ValueError("No HARTH rows selected; check subject CSV files")
    return selected


def evaluate_grouped_random_forest(
    examples: list[dict], *, feature_keys: list[str],
    test_fraction: float = 0.2, random_state: int = 42,
) -> dict:
    """Train/evaluate a baseline with group-disjoint holdout and report macro metrics."""
    if not examples or not feature_keys:
        raise ValueError("examples and feature_keys must be non-empty")
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import (
        accuracy_score, balanced_accuracy_score, classification_report,
        confusion_matrix, f1_score,
    )

    train, test = group_holdout_split(examples, test_fraction=test_fraction)
    x_train = [[float(row["features"][key]) for key in feature_keys] for row in train]
    x_test = [[float(row["features"][key]) for key in feature_keys] for row in test]
    y_train = [int(row["label"]) for row in train]
    y_test = [int(row["label"]) for row in test]
    if len(set(y_train)) < 2:
        raise ValueError("Training partition must contain at least two classes")
    model = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=2, class_weight="balanced_subsample",
        random_state=random_state, n_jobs=-1,
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test).tolist()
    labels = sorted(set(y_train).union(y_test))
    result = {
        "train_rows": len(train), "test_rows": len(test),
        "train_groups": len({str(row["group_id"]) for row in train}),
        "test_groups": len({str(row["group_id"]) for row in test}),
        "group_overlap": False,
        "features": feature_keys,
        "accuracy": float(accuracy_score(y_test, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, predictions)),
        "macro_f1": float(f1_score(y_test, predictions, average="macro", zero_division=0)),
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=labels).tolist(),
        "class_labels": labels,
        "classification_report": classification_report(
            y_test, predictions, labels=labels, output_dict=True, zero_division=0
        ),
        "model": "RandomForestClassifier(n_estimators=200,min_samples_leaf=2,class_weight=balanced_subsample)",
        "random_state": random_state,
        "interpretation": "Research baseline only; one deterministic group holdout is not an independent validation study.",
    }
    if len(labels) == 2:
        positive_index = list(model.classes_).index(1) if 1 in model.classes_ else None
        if positive_index is not None:
            scores = model.predict_proba(x_test)[:, positive_index].tolist()
            result["brier_score"] = sum(
                (score - truth) ** 2 for score, truth in zip(scores, y_test)
            ) / len(y_test)
            result["score_notice"] = "Random-forest scores are not assumed calibrated; Brier score alone does not establish calibration."
    return result


HYDRAULIC_CHANNELS = (
    "PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "EPS1",
    "FS1", "FS2", "TS1", "TS2", "TS3", "TS4", "VS1", "CE", "CP", "SE",
)


def _signal_summary(values: list[float]) -> dict[str, float]:
    if not values:
        raise ValueError("Hydraulic sensor cycle contains no samples")
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return {
        "mean": mean, "std": variance ** 0.5, "min": min(values),
        "max": max(values),
        "rms": (sum(value * value for value in values) / len(values)) ** 0.5,
        "delta": values[-1] - values[0],
    }


def load_hydraulic_examples(data_dir: str | Path, *, stable_only: bool = True) -> list[dict]:
    """Load UCI hydraulic test-rig cycle files and derive per-channel summaries."""
    root = Path(data_dir)
    profile_path = root / "profile.txt"
    if not profile_path.is_file():
        raise FileNotFoundError(profile_path)
    fields = ("cooler_condition", "valve_condition", "pump_leakage",
              "accumulator_pressure", "stable_flag")
    with profile_path.open("r", encoding="utf-8-sig", newline="") as stream:
        profiles = []
        for index, row in enumerate(csv.reader(stream, delimiter="\\t")):
            if len(row) < 5:
                raise ValueError(f"profile.txt cycle {index} has fewer than five target fields")
            try:
                profiles.append(dict(zip(fields, (float(value) for value in row[:5]))))
            except ValueError as error:
                raise ValueError(f"profile.txt cycle {index} has non-numeric targets") from error

    examples = [{"cycle_index": i, "targets": target, "features": {}}
                for i, target in enumerate(profiles)]
    for channel in HYDRAULIC_CHANNELS:
        path = root / f"{channel}.txt"
        if not path.is_file():
            raise FileNotFoundError(path)
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            count = 0
            for count, row in enumerate(csv.reader(stream, delimiter="\\t"), start=1):
                if count > len(examples):
                    raise ValueError(f"{channel}.txt contains more cycles than profile.txt")
                try:
                    summary = _signal_summary([float(value) for value in row if value.strip()])
                except ValueError as error:
                    raise ValueError(f"Invalid numeric sample in {channel}.txt cycle {count - 1}") from error
                for metric, value in summary.items():
                    examples[count - 1]["features"][f"{channel}_{metric}"] = value
            if count != len(examples):
                raise ValueError(f"{channel}.txt has {count} cycles; profile.txt has {len(examples)}")

    selected = []
    for item in examples:
        if stable_only and int(item["targets"]["stable_flag"]) != 0:
            continue
        item["label"] = int(item["targets"]["valve_condition"])
        selected.append(item)
    if not selected:
        raise ValueError("No hydraulic cycles remain after stable-cycle filtering")
    return selected


def temporal_holdout_split(examples: list[dict], *, test_fraction: float = 0.2):
    """Use later cycle indices only for test; never randomly shuffle temporal rows."""
    if not 0 < test_fraction < 1 or len(examples) < 2:
        raise ValueError("A valid test fraction and at least two cycles are required")
    ordered = sorted(examples, key=lambda row: int(row["cycle_index"]))
    n_test = max(1, min(len(ordered) - 1, round(len(ordered) * test_fraction)))
    return ordered[:-n_test], ordered[-n_test:]


def evaluate_temporal_random_forest(
    examples: list[dict], *, feature_keys: list[str], random_state: int = 42,
    test_fraction: float = 0.2,
) -> dict:
    """Evaluate valve-condition classification on a strictly later cycle holdout."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import (
        accuracy_score, balanced_accuracy_score, classification_report,
        confusion_matrix, f1_score,
    )
    train, test = temporal_holdout_split(examples, test_fraction=test_fraction)
    x_train = [[row["features"][key] for key in feature_keys] for row in train]
    x_test = [[row["features"][key] for key in feature_keys] for row in test]
    y_train = [row["label"] for row in train]
    y_test = [row["label"] for row in test]
    if len(set(y_train)) < 2:
        raise ValueError("Training partition must contain at least two target classes")
    model = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=2, class_weight="balanced_subsample",
        random_state=random_state, n_jobs=-1,
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test).tolist()
    labels = sorted(set(y_train).union(y_test))
    return {
        "train_rows": len(train), "test_rows": len(test),
        "train_cycle_range": [train[0]["cycle_index"], train[-1]["cycle_index"]],
        "test_cycle_range": [test[0]["cycle_index"], test[-1]["cycle_index"]],
        "temporal_order_preserved": train[-1]["cycle_index"] < test[0]["cycle_index"],
        "target": "valve_condition_percent", "features": feature_keys,
        "accuracy": float(accuracy_score(y_test, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, predictions)),
        "macro_f1": float(f1_score(y_test, predictions, average="macro", zero_division=0)),
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=labels).tolist(),
        "class_labels": labels,
        "classification_report": classification_report(
            y_test, predictions, labels=labels, output_dict=True, zero_division=0
        ),
        "model": "RandomForestClassifier(n_estimators=200,min_samples_leaf=2,class_weight=balanced_subsample)",
        "random_state": random_state,
        "interpretation": "One chronological holdout on a laboratory test rig is not independent site or machine validation.",
    }
