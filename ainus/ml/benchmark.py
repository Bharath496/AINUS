"""Reproducible asset-held-out benchmark for labelled canonical feature CSVs."""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix, f1_score,
    precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit

FEATURES = ["temperature", "vibration", "pressure", "current", "operating_hours"]
REQUIRED = {"asset_id", "observed_at", "fault_label", *FEATURES}


def run_benchmark(csv_path: str | Path, output_dir: str | Path, seed: int = 42) -> dict:
    source = Path(csv_path)
    raw = source.read_bytes()
    frame = pd.read_csv(source)
    missing = sorted(REQUIRED - set(frame.columns))
    if missing:
        raise ValueError(f"Missing benchmark columns: {', '.join(missing)}")
    frame = frame.dropna(subset=["asset_id", "observed_at", "fault_label", *FEATURES])
    frame["fault_label"] = frame["fault_label"].astype(int)
    if not set(frame["fault_label"].unique()).issubset({0, 1}):
        raise ValueError("fault_label must contain only 0 or 1")
    if frame["asset_id"].nunique() < 2:
        raise ValueError("At least two distinct assets are required for asset-held-out evaluation")
    frame = frame.sort_values(["asset_id", "observed_at"], kind="stable")
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    train_idx, test_idx = next(splitter.split(frame, frame["fault_label"], groups=frame["asset_id"]))
    train, test = frame.iloc[train_idx], frame.iloc[test_idx]
    if train["fault_label"].nunique() < 2 or test["fault_label"].nunique() < 2:
        raise ValueError(
            "Asset-held-out split does not contain both classes in train and test. "
            "Add more assets with both healthy and fault examples."
        )

    model = RandomForestClassifier(
        n_estimators=300, max_depth=10, min_samples_leaf=2,
        class_weight="balanced", random_state=seed, n_jobs=-1,
    )
    model.fit(train[FEATURES].to_numpy(dtype=float), train["fault_label"].to_numpy())
    probabilities = model.predict_proba(test[FEATURES].to_numpy(dtype=float))[:, 1]
    predictions = (probabilities >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(test["fault_label"], predictions, labels=[0, 1]).ravel()
    metrics = {
        "accuracy": float(accuracy_score(test["fault_label"], predictions)),
        "precision": float(precision_score(test["fault_label"], predictions, zero_division=0)),
        "recall": float(recall_score(test["fault_label"], predictions, zero_division=0)),
        "f1": float(f1_score(test["fault_label"], predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(test["fault_label"], probabilities)),
        "roc_auc": float(roc_auc_score(test["fault_label"], probabilities)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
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
        "dataset": {
            "file_name": source.name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "rows_after_required_field_filter": int(len(frame)),
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "train_assets": sorted(train["asset_id"].astype(str).unique().tolist()),
            "test_assets": sorted(test["asset_id"].astype(str).unique().tolist()),
        },
        "features": FEATURES,
        "label": "fault_label",
        "split_strategy": "GroupShuffleSplit by asset_id; held-out assets are never in training",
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
    parser.add_argument("--csv", required=True, help="Labelled CSV with asset_id, observed_at, five features and fault_label")
    parser.add_argument("--output", default="artifacts/benchmark")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = run_benchmark(args.csv, args.output, args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
