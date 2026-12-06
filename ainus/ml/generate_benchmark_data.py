"""Generate an explicitly synthetic labelled dataset to smoke-test the benchmark."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

FIELDS = [
    "asset_id", "observed_at", "temperature", "vibration", "pressure",
    "current", "operating_hours", "fault_label",
]


def generate(output: str | Path, seed: int = 42, assets: int = 8, rows_per_asset: int = 200):
    if assets < 4 or rows_per_asset < 20:
        raise ValueError("Use at least 4 assets and 20 rows per asset for this demo generator")
    rng = np.random.default_rng(seed)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for asset_index in range(assets):
            asset_bias = rng.normal(0, 1)
            fault_start = int(rows_per_asset * 0.75)
            for cycle in range(rows_per_asset):
                fault = int(cycle >= fault_start)
                writer.writerow({
                    "asset_id": f"synthetic-asset-{asset_index + 1:02d}",
                    "observed_at": (start + timedelta(minutes=cycle)).isoformat(),
                    "temperature": round(float(rng.normal(82 + asset_bias * 2, 4) if fault else rng.normal(65 + asset_bias, 3)), 4),
                    "vibration": round(float(rng.normal(0.85, 0.08) if fault else rng.normal(0.30, 0.04)), 5),
                    "pressure": round(float(rng.normal(4.7, 0.2) if fault else rng.normal(5.4, 0.15)), 4),
                    "current": round(float(rng.normal(13.5, 0.8) if fault else rng.normal(10.5, 0.5)), 4),
                    "operating_hours": cycle * 10,
                    "fault_label": fault,
                })
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/synthetic_benchmark.csv")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--assets", type=int, default=8)
    parser.add_argument("--rows-per-asset", type=int, default=200)
    args = parser.parse_args()
    print(generate(args.output, args.seed, args.assets, args.rows_per_asset))


if __name__ == "__main__":
    main()
