"""Run reproducible validation baselines on downloaded OULAD, HARTH and hydraulic data."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ainus.dataset_validation import (
    evaluate_grouped_random_forest,
    HYDRAULIC_CHANNELS,
    evaluate_temporal_random_forest,
    load_harth_examples,
    load_hydraulic_examples,
    load_oulad_examples,
    sha256_file,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oulad-dir", type=Path, help="Directory containing studentInfo.csv and studentVle.csv")
    parser.add_argument("--oulad-cutoff-day", type=int, default=30)
    parser.add_argument("--harth-dir", type=Path, help="Directory containing per-subject S###.csv files")
    parser.add_argument("--hydraulic-dir", type=Path, help="Directory containing UCI hydraulic sensor matrices and profile.txt")
    parser.add_argument("--harth-sample-every", type=int, default=100,
                        help="Keep one row per N samples per subject (default: 100)")
    args = parser.parse_args()
    reports = {}

    if args.oulad_dir:
        examples = load_oulad_examples(args.oulad_dir, cutoff_day=args.oulad_cutoff_day)
        reports["oulad"] = {
            "source_files": {
                name: sha256_file(args.oulad_dir / name)
                for name in ("studentInfo.csv", "studentVle.csv")
            },
            "cutoff_day": args.oulad_cutoff_day,
            "label_definition": "1=Fail/Withdrawn; 0=Pass/Distinction",
            "evaluation": evaluate_grouped_random_forest(
                examples,
                feature_keys=["clicks_to_cutoff", "active_days_to_cutoff",
                              "mean_clicks_per_active_day"],
            ),
        }

    if args.harth_dir:
        files = sorted(args.harth_dir.glob("S*.csv"))
        if not files:
            raise FileNotFoundError(f"No S###.csv subject files found in {args.harth_dir}")
        examples = load_harth_examples(files, sample_every=args.harth_sample_every)
        reports["harth"] = {
            "source_files": {path.name: sha256_file(path) for path in files},
            "sample_every": args.harth_sample_every,
            "evaluation": evaluate_grouped_random_forest(
                examples, feature_keys=[
                    "back_x", "back_y", "back_z", "thigh_x", "thigh_y", "thigh_z",
                ],
            ),
        }

    if args.hydraulic_dir:
        examples = load_hydraulic_examples(args.hydraulic_dir, stable_only=True)
        files = [args.hydraulic_dir / "profile.txt"] + [
            args.hydraulic_dir / f"{channel}.txt" for channel in HYDRAULIC_CHANNELS
        ]
        feature_keys = sorted(examples[0]["features"])
        reports["hydraulic_condition_monitoring"] = {
            "source_files": {path.name: sha256_file(path) for path in files},
            "stable_cycle_filter": "stable_flag == 0 (per UCI documentation)",
            "evaluation": evaluate_temporal_random_forest(
                examples, feature_keys=feature_keys,
            ),
        }

    if not reports:
        parser.error("provide at least one of --oulad-dir, --harth-dir or --hydraulic-dir")
    print(json.dumps(reports, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
