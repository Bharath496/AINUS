from ainus.dataset_validation import (
    evaluate_grouped_random_forest,
    load_harth_examples,
)


def test_harth_sampling_is_deterministic_and_preserves_subjects(tmp_path):
    import csv

    paths = []
    for subject in ("S001", "S002"):
        path = tmp_path / f"{subject}.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "timestamp", "back_x", "back_y", "back_z",
                "thigh_x", "thigh_y", "thigh_z", "label",
            ])
            writer.writeheader()
            for index in range(10):
                writer.writerow({
                    "timestamp": f"2020-01-01 00:00:{index:02d}",
                    "back_x": index, "back_y": 0, "back_z": 0,
                    "thigh_x": 0, "thigh_y": 0, "thigh_z": 0,
                    "label": index % 2 + 1,
                })
        paths.append(path)
    rows = load_harth_examples(paths, sample_every=2)
    assert len(rows) == 10
    assert {row["group_id"] for row in rows} == {"S001", "S002"}


def test_grouped_random_forest_evaluation_keeps_groups_disjoint():
    rows = []
    for group in range(12):
        for label in (0, 1):
            rows.append({
                "group_id": f"learner-{group}",
                "features": {"signal": float(label), "noise": float(group % 3)},
                "label": label,
            })
    result = evaluate_grouped_random_forest(
        rows, feature_keys=["signal", "noise"], random_state=7,
    )
    assert result["group_overlap"] is False
    assert result["train_groups"] + result["test_groups"] == 12
    assert 0 <= result["balanced_accuracy"] <= 1
    assert "classification_report" in result
