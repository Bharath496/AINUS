import csv

import pytest

from ainus.dataset_validation import (
    binary_classification_metrics,
    group_holdout_split,
    iter_harth_rows,
    load_oulad_examples,
    sha256_file,
)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_oulad_loader_uses_only_activity_before_cutoff_and_maps_outcomes(tmp_path):
    write_csv(tmp_path / "studentInfo.csv", [
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "1", "final_result": "Fail"},
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "2", "final_result": "Pass"},
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "3", "final_result": "Withdrawn"},
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "4", "final_result": "Unknown"},
    ])
    write_csv(tmp_path / "studentVle.csv", [
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "1", "date": "2", "sum_click": "8"},
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "1", "date": "35", "sum_click": "100"},
        {"code_module": "AAA", "code_presentation": "2013B", "id_student": "2", "date": "3", "sum_click": "4"},
    ])
    rows = load_oulad_examples(tmp_path, cutoff_day=10)
    assert len(rows) == 3
    assert rows[0]["features"]["clicks_to_cutoff"] == 8
    assert rows[0]["label"] == 1
    assert rows[1]["label"] == 0
    assert rows[2]["features"]["clicks_to_cutoff"] == 0


def test_harth_loader_assigns_subject_and_parses_axes(tmp_path):
    path = tmp_path / "S001.csv"
    write_csv(path, [{
        "timestamp": "2020-01-01 00:00:00", "back_x": "0.1", "back_y": "0.2",
        "back_z": "0.3", "thigh_x": "0.4", "thigh_y": "0.5",
        "thigh_z": "0.6", "label": "1",
    }])
    rows = list(iter_harth_rows([path]))
    assert rows[0]["group_id"] == "S001"
    assert rows[0]["features"]["back_x"] == pytest.approx(0.1)
    assert rows[0]["label"] == 1


def test_group_holdout_never_splits_the_same_group():
    rows = [{"group_id": f"S{i}", "x": i} for i in range(10) for _ in range(2)]
    train, test = group_holdout_split(rows)
    assert {row["group_id"] for row in train}.isdisjoint(
        {row["group_id"] for row in test}
    )
    assert train and test


def test_metrics_are_computed_and_reject_invalid_inputs():
    result = binary_classification_metrics([0, 1, 1, 0], [0, 1, 0, 0], [0.1, 0.8, 0.4, 0.2])
    assert result["confusion_matrix"] == {"tn": 2, "fp": 0, "fn": 1, "tp": 1}
    assert result["balanced_accuracy"] == pytest.approx(0.75)
    with pytest.raises(ValueError):
        binary_classification_metrics([0], [1, 0], [0.5])


def test_checksum_is_stable(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("sample\n", encoding="utf-8")
    assert sha256_file(path) == sha256_file(path)
