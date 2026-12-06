"""Reproducible asset-held-out benchmark for labelled feature CSVs."""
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
REQUIRED = {"asset_id", "observed_at", "fault_label", *FEATURES}


def run_benchmark(
    csv_path: str | Path,
    output_dir: str | Path,
    seed: int = 42,
    dataset_source: str = "unspecified",
    dataset_license: str = "unspecified",
    label_provenance: str = "unspecified",
) -> dict:
    source = Path(csv_path)
    raw = source.read_bytes()
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = sorted(REQUIRED - set(reader.fieldnames or []))
        if missing:
            raise ValueError(f"Missing benchmark columns: {', '.join(missing)}")
        rows = list(reader)

    input_rows = len(rows)
    rows = [
        row for row in rows
        if row.get("asset_id") and row.get("observed_at")
        and all(row.get(feature) not in (None, "") for feature in FEATURES)
        and row.get("fault_label") not in (None, "")
    ]
    if not rows:
        raise ValueError("No complete benchmark rows remain after required-field filtering")

    parsed_times = []
    for row_number, row in enumerate(rows, start=2):
        try:
            observed_at = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
            if observed_at.tzinfo is None or observed_at.utcoffset() is None:
                raise ValueError("timestamp has no timezone")
            parsed_times.append(observed_at.astimezone(timezone.utc).timestamp())
        except ValueError as error:
            raise ValueError(
                f"Invalid observed_at timestamp on benchmark row {row_number}: {error}"
            ) from error

    try:
        x = np.asarray(
            [[float(row[name]) for name in FEATURES] for row in rows], dtype=float
        )
        y = np.asarray([int(row["fault_label"]) for row in rows], dtype=int)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Invalid numeric feature or fault_label value: {error}") from error
    if not np.isfinite(x).all():
        raise ValueError("Feature values must be finite numbers")
    if not set(np.unique(y)).issubset({0, 1}):
        raise ValueError("fault_label must contain only 0 or 1")

    groups = np.asarray([row["asset_id"] for row in rows])
    if len(np.unique(groups)) < 2:
        raise ValueError("At least two distinct assets are required for asset-held-out evaluation")

    order = sorted(range(len(rows)), key=lambda i: (groups[i], parsed_times[i], i))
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
            "sha256": hashlib.sha256(raw).hexdigest(),
            "input_rows": int(input_rows),
            "rows_after_required_field_filter": int(len(rows)),
            "dropped_incomplete_rows": int(input_rows - len(rows)),
            "source": dataset_source,
            "license": dataset_license,
            "label_provenance": label_provenance,
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "train_assets": sorted(np.unique(groups[train_idx]).tolist()),
            "test_assets": sorted(np.unique(groups[test_idx]).tolist()),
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
            "GroupShuffleSplit by asset_id; held-out assets are never in training"
        ),
        "code_revision": revision,
        "metrics": metrics,
        "limitations": [
            "Requires independently labelled data with at least two assets and both classes in each split.",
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
        help="Labelled CSV with asset_id, observed_at, five features and fault_label",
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
