"""Generate a canonical-format synthetic labelled dataset for benchmark smoke tests."""
import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

FIELDS = [
    "event_id", "organization_id", "site_id", "asset_id", "source_id",
    "source_protocol", "observed_at", "sequence_number", "quality",
    "measurements_json", "fault_label",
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
            asset_id = f"synthetic-asset-{asset_index + 1:02d}"
            asset_bias = rng.normal(0, 1)
            fault_start = int(rows_per_asset * 0.75)
            for cycle in range(rows_per_asset):
                fault = int(cycle >= fault_start)
                measurements = {
                    "temperature_c": {
                        "value": round(float(rng.normal(82 + asset_bias * 2, 4) if fault else rng.normal(65 + asset_bias, 3)), 4),
                        "unit": "Cel", "sensor_id": f"{asset_id}-temp", "quality": "good",
                    },
                    "vibration_mm_s": {
                        "value": round(float(rng.normal(0.85, 0.08) if fault else rng.normal(0.30, 0.04)), 5),
                        "unit": "mm/s", "sensor_id": f"{asset_id}-vib", "quality": "good",
                    },
                    "pressure_bar": {
                        "value": round(float(rng.normal(4.7, 0.2) if fault else rng.normal(5.4, 0.15)), 4),
                        "unit": "bar", "sensor_id": f"{asset_id}-pressure", "quality": "good",
                    },
                    "current_a": {
                        "value": round(float(rng.normal(13.5, 0.8) if fault else rng.normal(10.5, 0.5)), 4),
                        "unit": "A", "sensor_id": f"{asset_id}-current", "quality": "good",
                    },
                    "operating_hours": {
                        "value": cycle * 10, "unit": "h",
                        "sensor_id": f"{asset_id}-runtime", "quality": "good",
                    },
                }
                writer.writerow({
                    "event_id": f"{asset_id}-event-{cycle:05d}",
                    "organization_id": "synthetic-benchmark",
                    "site_id": "synthetic-site-01",
                    "asset_id": asset_id,
                    "source_id": "ainus-synthetic-generator",
                    "source_protocol": "synthetic",
                    "observed_at": (start + timedelta(minutes=cycle)).isoformat(),
                    "sequence_number": cycle,
                    "quality": "good",
                    "measurements_json": json.dumps(measurements, separators=(",", ":"), sort_keys=True),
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
