from ainus.dataset_validation import (
    HYDRAULIC_CHANNELS,
    evaluate_temporal_random_forest,
    load_hydraulic_examples,
    temporal_holdout_split,
)


def test_hydraulic_loader_extracts_features_and_filters_unstable_cycles(tmp_path):
    profile_rows = [
        "100\t100\t0\t130\t0",
        "100\t90\t1\t115\t1",
        "20\t80\t2\t100\t0",
    ]
    (tmp_path / "profile.txt").write_text("\n".join(profile_rows), encoding="utf-8")
    for channel in HYDRAULIC_CHANNELS:
        (tmp_path / f"{channel}.txt").write_text(
            "1\t2\t3\n4\t5\t6\n7\t8\t9\n", encoding="utf-8"
        )
    rows = load_hydraulic_examples(tmp_path, stable_only=True)
    assert [row["cycle_index"] for row in rows] == [0, 2]
    assert rows[0]["label"] == 100
    assert rows[0]["features"]["PS1_mean"] == 2
    assert rows[0]["features"]["PS1_rms"] > 0


def test_hydraulic_temporal_split_keeps_later_cycles_in_test():
    rows = [{"cycle_index": index, "label": index % 2,
             "features": {"signal": float(index % 2)}} for index in range(20)]
    train, test = temporal_holdout_split(rows, test_fraction=0.2)
    assert train[-1]["cycle_index"] < test[0]["cycle_index"]
    result = evaluate_temporal_random_forest(rows, feature_keys=["signal"])
    assert result["temporal_order_preserved"] is True
    assert result["test_cycle_range"] == [16, 19]
