import csv
from datetime import datetime, timedelta, timezone

from ainus.ml.benchmark import run_benchmark


def test_benchmark_is_asset_held_out_and_reproducible(tmp_path):
    source = tmp_path / "labelled.csv"
    fields = ["asset_id", "observed_at", "temperature", "vibration",
              "pressure", "current", "operating_hours", "fault_label"]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with source.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for asset in range(8):
            for row in range(40):
                fault = row >= 20
                writer.writerow({
                    "asset_id": f"asset-{asset}",
                    "observed_at": (start + timedelta(days=row)).isoformat(),
                    "temperature": 82 if fault else 65,
                    "vibration": 0.8 if fault else 0.3,
                    "pressure": 4.8 if fault else 5.4,
                    "current": 13.5 if fault else 10.5,
                    "operating_hours": row * 10,
                    "fault_label": int(fault),
                })
    report_a = run_benchmark(source, tmp_path / "run-a", seed=42)
    report_b = run_benchmark(source, tmp_path / "run-b", seed=42)
    assert report_a["dataset"]["test_assets"]
    assert set(report_a["dataset"]["train_assets"]).isdisjoint(report_a["dataset"]["test_assets"])
    assert report_a["metrics"] == report_b["metrics"]
    assert report_a["metrics"]["random_forest"]["f1"] >= report_a["metrics"]["majority_baseline"]["f1"]
    assert report_a["dataset"]["sha256"]
    assert report_a["environment"]["scikit_learn"]
    assert report_a["dataset"]["dropped_incomplete_rows"] == 0
    assert (tmp_path / "run-a" / "fault_model.joblib").exists()
    assert (tmp_path / "run-a" / "benchmark_report.json").exists()
