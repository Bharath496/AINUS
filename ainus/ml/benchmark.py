"""Reproducible asset-held-out benchmark using canonical event CSV plus labels."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit

FEATURES = ["temperature", "vibration", "pressure", "current", "operating_hours"]
ALIASES = {
    "temperature": ("temperature", "temperature_c"),
    "vibration": ("vibration", "vibration_mm_s"),
    "pressure": ("pressure", "pressure_bar"),
    "current": ("current", "current_a"),
    "operating_hours": ("operating_hours",),
}
REQUIRED = {
    "event_id", "organization_id", "site_id", "asset_id", "source_id",
    "observed_at", "measurements_json", "fault_label",
}


def _extract_features(row: dict) -> tuple[dict[str, float], dict[str, str]] | None:
    if row.get("quality", "good") != "good":
        return None
    raw = json.loads(row["measurements_json"])
    if not isinstance(raw, dict):
        raise ValueError("measurements_json must be a JSON object")
    values = {}
    units = {}
    for feature, aliases in ALIASES.items():
        match = next((raw[name] for name in aliases if name in raw), None)
        if not isinstance(match, dict) or match.get("quality", "good") != "good":
            return None
        value = match.get("value")
        unit = match.get("unit")
        if value is None or not unit:
            return None
        numeric = float(value)
        if not np.isfinite(numeric):
            raise ValueError(f"{feature} must be finite")
        values[feature] = numeric
        units[feature] = str(unit)
    return values, units


def run_benchmark(
    csv_path: str | Path,
    output_dir: str | Path,
    seed: int = 42,
    dataset_source: str = "unspecified",
    dataset_license: str = "unspecified",
    label_provenance: str = "unspecified",
) -> dict:
    source = Path(csv_path)
    raw_bytes = source.read_bytes()
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, restkey="__extra_fields__")
        headers = reader.fieldnames or []
        if any(not name or not name.strip() for name in headers):
            raise ValueError("Benchmark CSV column names must not be blank")
        missing = sorted(REQUIRED - set(headers))
        if missing:
            raise ValueError(f"Missing canonical benchmark columns: {', '.join(missing)}")
        if len(headers) != len(set(headers)):
            raise ValueError("Benchmark CSV contains duplicate column names")
        rows = list(reader)

    input_rows = len(rows)
    usable = []
    units_by_feature = {feature: set() for feature in FEATURES}
    seen_event_ids = set()
    organizations = set()

    for row_number, row in enumerate(rows, start=2):
        if row.get("__extra_fields__"):
            raise ValueError(f"Benchmark row {row_number} has unheaded extra fields")
        if any(not row.get(name) for name in REQUIRED):
            continue
        try:
            observed_at = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
            if observed_at.tzinfo is None or observed_at.utcoffset() is None:
                raise ValueError("observed_at timestamp has no timezone")
            observed_epoch = observed_at.astimezone(timezone.utc).timestamp()
            features = _extract_features(row)
            if features is None:
                continue
            values, units = features
            label = int(row["fault_label"])
            if label not in (0, 1) or str(label) != row["fault_label"].strip():
                raise ValueError("fault_label must be exactly 0 or 1")
            event_key = (row["organization_id"], row["event_id"])
            if event_key in seen_event_ids:
                raise ValueError("duplicate organization_id/event_id")
            seen_event_ids.add(event_key)
            organizations.add(row["organization_id"])
            for feature, unit in units.items():
                units_by_feature[feature].add(unit)
            usable.append({
                "group": f'{row["site_id"]}/{row["asset_id"]}',
                "asset_id": row["asset_id"],
                "observed_epoch": observed_epoch,
                "values": values,
                "label": label,
            })
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            raise ValueError(f"Invalid benchmark row {row_number}: {error}") from error

    if len(organizations) > 1:
        raise ValueError("A benchmark dataset must contain exactly one organization")
    if not usable:
        raise ValueError("No complete canonical events with all required good-quality channels")
    inconsistent_units = {
        feature: sorted(units)
        for feature, units in units_by_feature.items()
        if len(units) != 1
    }
    if inconsistent_units:
        raise ValueError(
            "Each feature must use one consistent unit across the dataset: "
            + json.dumps(inconsistent_units, sort_keys=True)
        )

    x = np.asarray(
        [[item["values"][feature] for feature in FEATURES] for item in usable],
        dtype=float,
    )
    y = np.asarray([item["label"] for item in usable], dtype=int)
    groups = np.asarray([item["group"] for item in usable])
    if len(np.unique(groups)) < 2:
        raise ValueError("At least two distinct site/asset groups are required")
    if len(np.unique(y)) < 2:
        raise ValueError("The dataset must contain healthy and fault labels")

    order = sorted(
        range(len(usable)),
        key=lambda i: (groups[i], usable[i]["observed_epoch"], i),
    )
    x, y, groups = x[order], y[order], groups[order]
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    train_idx, test_idx = next(splitter.split(x, y, groups=groups))
    if len(np.unique(y[train_idx])) < 2 or len(np.unique(y[test_idx])) < 2:
        raise ValueError(
            "Asset-held-out split does not contain both classes in train and test. "
            "Add more assets with healthy and fault examples."
        )

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=10,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(x[train_idx], y[train_idx])
    baseline = DummyClassifier(strategy="prior")
    baseline.fit(x[train_idx], y[train_idx])

    def evaluate(estimator):
        probabilities = estimator.predict_proba(x[test_idx])[:, 1]
        predictions = (probabilities >= 0.5).astype(int)
        tn, fp, fn, tp = confusion_matrix(
            y[test_idx], predictions, labels=[0, 1]
        ).ravel()
        return {
            "accuracy": float(accuracy_score(y[test_idx], predictions)),
            "precision": float(precision_score(y[test_idx], predictions, zero_division=0)),
            "recall": float(recall_score(y[test_idx], predictions, zero_division=0)),
            "f1": float(f1_score(y[test_idx], predictions, zero_division=0)),
            "pr_auc": float(average_precision_score(y[test_idx], probabilities)),
            "roc_auc": float(roc_auc_score(y[test_idx], probabilities)),
            "confusion_matrix": {
                "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)
            },
        }

    metrics = {
        "majority_baseline": evaluate(baseline),
        "random_forest": evaluate(model),
    }
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, output / "fault_model.joblib")
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = "unavailable"

    report = {
        "benchmark_version": "1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "environment": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "dataset": {
            "file_name": source.name,
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "input_rows": int(input_rows),
            "usable_rows": int(len(usable)),
            "dropped_incomplete_rows": int(input_rows - len(usable)),
            "source": dataset_source,
            "license": dataset_license,
            "label_provenance": label_provenance,
            "feature_units": {key: next(iter(value)) for key, value in units_by_feature.items()},
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "train_asset_groups": sorted(np.unique(groups[train_idx]).tolist()),
            "test_asset_groups": sorted(np.unique(groups[test_idx]).tolist()),
        },
        "features": FEATURES,
        "label": "fault_label",
        "model_parameters": {
            "n_estimators": 300,
            "max_depth": 10,
            "min_samples_leaf": 2,
            "class_weight": "balanced",
            "random_state": seed,
        },
        "split_strategy": (
            "GroupShuffleSplit by site_id/asset_id; held-out asset groups never appear in training"
        ),
        "code_revision": revision,
        "metrics": metrics,
        "limitations": [
            "Requires independently labelled canonical events with consistent units and all five good-quality channels.",
            "One random group split is a baseline, not a complete statistical comparison.",
            "Do not interpret these metrics as field performance unless the dataset is representative and independently governed.",
        ],
    }
    (output / "benchmark_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--csv", required=True,
        help="Canonical event CSV with an additional binary fault_label column",
    )
    parser.add_argument("--output", default="artifacts/benchmark")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dataset-source", default="unspecified")
    parser.add_argument("--dataset-license", default="unspecified")
    parser.add_argument("--label-provenance", default="unspecified")
    args = parser.parse_args()
    report = run_benchmark(
        args.csv,
        args.output,
        args.seed,
        args.dataset_source,
        args.dataset_license,
        args.label_provenance,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
