from ainus.ml.benchmark import run_benchmark
from ainus.ml.generate_benchmark_data import generate


def test_benchmark_is_asset_held_out_and_reproducible(tmp_path):
    source = generate(
        tmp_path / "labelled.csv",
        seed=42,
        assets=8,
        rows_per_asset=40,
    )
    report_a = run_benchmark(
        source,
        tmp_path / "run-a",
        seed=42,
        dataset_source="AINUS synthetic generator",
        dataset_license="MIT project-generated demo data",
        label_provenance="synthetic rule labels",
    )
    report_b = run_benchmark(source, tmp_path / "run-b", seed=42)
    assert report_a["dataset"]["test_asset_groups"]
    assert set(report_a["dataset"]["train_asset_groups"]).isdisjoint(
        report_a["dataset"]["test_asset_groups"]
    )
    assert report_a["metrics"] == report_b["metrics"]
    assert report_a["metrics"]["random_forest"]["f1"] >= report_a["metrics"]["majority_baseline"]["f1"]
    assert report_a["dataset"]["sha256"]
    assert report_a["environment"]["scikit_learn"]
    assert report_a["dataset"]["dropped_incomplete_rows"] == 0
    assert report_a["dataset"]["label_provenance"] == "synthetic rule labels"
    assert (tmp_path / "run-a" / "fault_model.joblib").exists()
    assert (tmp_path / "run-a" / "benchmark_report.json").exists()
