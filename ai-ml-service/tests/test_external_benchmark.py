from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.external_benchmark import (
    EXPERIMENT_PROVENANCE,
    EXPERIMENT_TYPE,
    build_benchmark_past_only_features,
    compute_croston_sba_one_step_series,
    compute_paired_sku_bootstrap_uncertainty,
    prepare_dataco_item_daily_demand,
    run_dataco_sku_benchmark,
)


def _make_sample_dataco_df() -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=90, freq="D")
    rows = []
    for idx, dt in enumerate(dates):
        rows.append(
            {
                "Product Card Id": 502,
                "Product Name": "Dense Item 502",
                "Order Status": "COMPLETE",
                "order date (DateOrders)": dt.strftime("%m/%d/%Y 10:00"),
                "Order Item Quantity": 10 + (idx % 5),
            }
        )
        if idx % 3 == 0:
            rows.append(
                {
                    "Product Card Id": 191,
                    "Product Name": "Intermittent Item 191",
                    "Order Status": "COMPLETE",
                    "order date (DateOrders)": dt.strftime("%m/%d/%Y 14:30"),
                    "Order Item Quantity": 2 + (idx % 3),
                }
            )
    rows.append(
        {
            "Product Card Id": 502,
            "Product Name": "Dense Item 502",
            "Order Status": "CANCELED",
            "order date (DateOrders)": "01/15/2024 12:00",
            "Order Item Quantity": 5,
        }
    )
    rows.append(
        {
            "Product Card Id": 502,
            "Product Name": "Dense Item 502",
            "Order Status": "SUSPECTED_FRAUD",
            "order date (DateOrders)": "01/16/2024 12:00",
            "Order Item Quantity": 4,
        }
    )
    rows.append(
        {
            "Product Card Id": 999,
            "Product Name": "Short-Lived Item 999",
            "Order Status": "COMPLETE",
            "order date (DateOrders)": "01/10/2024 09:00",
            "Order Item Quantity": 3,
        }
    )
    return pd.DataFrame(rows)


def test_dataco_item_aggregation_excludes_canceled_and_prevents_leakage():
    raw_df = _make_sample_dataco_df()
    daily, assumptions = prepare_dataco_item_daily_demand(
        raw_df, min_active_days=20, fill_calendar_zeros=True
    )
    assert sorted(daily["sku"].unique().tolist()) == ["DATACO-SKU-191", "DATACO-SKU-502"]
    assert assumptions["excluded_order_line_counts"] == {"CANCELED": 1, "SUSPECTED_FRAUD": 1}
    assert assumptions["excluded_sku_count"] == 1
    assert assumptions["selected_sku_count"] == 2

    jan15 = daily[(daily["sku"] == "DATACO-SKU-502") & (daily["demand_date"] == "2024-01-15")]
    assert float(jan15["daily_demand"].iloc[0]) == 14.0

    feat_before, _ = build_benchmark_past_only_features(daily)

    # Mutating the last day's target must NOT alter any prior row's lag, rolling, or Croston SBA feature
    daily_mutated = daily.copy()
    last_dt = daily_mutated["demand_date"].max()
    daily_mutated.loc[daily_mutated["demand_date"] == last_dt, "daily_demand"] = 9999.0
    feat_after, _ = build_benchmark_past_only_features(daily_mutated)

    prior_before = feat_before[feat_before["demand_date"] < last_dt].reset_index(drop=True)
    prior_after = feat_after[feat_after["demand_date"] < last_dt].reset_index(drop=True)
    pd.testing.assert_frame_equal(prior_before, prior_after)


def test_croston_sba_causal_nonnegative_and_short_or_zero_histories():
    # Zero-only history yields exact 0.0 without NaN or division by zero
    zero_preds = compute_croston_sba_one_step_series([0.0, 0.0, 0.0, 0.0], alpha=0.1)
    assert np.all(zero_preds == 0.0)

    # Very short 1-item and 3-item histories remain finite and nonnegative
    one_item = compute_croston_sba_one_step_series([12.0], alpha=0.1)
    assert np.all(one_item == 0.0)

    short = compute_croston_sba_one_step_series([10.0, 0.0, 10.0, 0.0], alpha=0.1)
    assert np.all(np.isfinite(short))
    assert np.all(short >= 0.0)
    # t=0: prior empty -> 0.0
    assert short[0] == 0.0
    # t=1: z=10, p=1, SBA factor (1 - 0.1/2) = 0.95 -> 9.5
    assert short[1] == pytest.approx(9.5)
    # t=2: y[1]=0 so z=10, p=1 unchanged -> 9.5
    assert short[2] == pytest.approx(9.5)
    # t=3: at t=2 q=2 and y[2]=10 -> z=10, p=0.1*2 + 0.9*1 = 1.1 -> 0.95 * 10 / 1.1
    assert short[3] == pytest.approx(0.95 * (10.0 / 1.1))

    # Non-leakage check on direct series call: changing future y[3] does not alter preds[0..3]
    short_future_changed = compute_croston_sba_one_step_series([10.0, 0.0, 10.0, 5000.0], alpha=0.1)
    np.testing.assert_allclose(short[:4], short_future_changed[:4])


def test_rolling_origin_benchmark_fold_parity_sba_metrics_and_labels():
    raw_df = _make_sample_dataco_df()
    result = run_dataco_sku_benchmark(
        raw_df=raw_df,
        min_active_days=20,
        n_folds=4,
        min_train_fraction=0.5,
        sba_alpha=0.1,
        dataset_label="SyntheticUnitFixture.csv",
    )

    assert result["experiment_type"] == EXPERIMENT_TYPE
    assert result["provenance"] == EXPERIMENT_PROVENANCE
    assert result["is_real_factory_history"] is False
    assert result["connected_to_live_reordering"] is False
    assert "order-demand proxy" in result["target_description"]
    assert "Rolling 1-day-ahead" in result["forecast_horizon"]
    assert "NOT factory accuracy" in result["disclaimer"]

    models_in_board = {row["model"] for row in result["leaderboard"]}
    assert "Croston_SBA" in models_in_board
    assert "Baseline_Rolling_30d" in models_in_board

    folds = result["folds"]
    assert len(folds) == 4
    total_fold_test_rows = 0
    for idx, f in enumerate(folds):
        assert f["train_date_range"][1] < f["test_date_range"][0]
        if idx > 0:
            assert folds[idx - 1]["test_date_range"][1] < f["test_date_range"][0]
        total_fold_test_rows += f["test_rows"]
        # Fold parity: Croston_SBA and Baseline_Rolling_30d evaluated on identical rows and have finite metrics
        assert "Croston_SBA" in f["metrics"]
        assert "Baseline_Rolling_30d" in f["metrics"]
        assert f["metrics"]["Croston_SBA"]["mae"] >= 0.0
        assert f["metrics"]["Croston_SBA"]["mase_vs_naive_1d"] is not None

    assert total_fold_test_rows == result["total_oof_rows"]
    assert len(result["per_sku_metrics"]) == result["sku_count"] == 2
    assert {r["sku"] for r in result["per_sku_metrics"]} == {"DATACO-SKU-191", "DATACO-SKU-502"}
    assert "sba_vs_rolling_30d" in result
    assert "paired_uncertainty" in result["sba_vs_rolling_30d"]
    assert "overall" in result["sba_vs_rolling_30d"]["paired_uncertainty"]
    assert "intermittent_metric_limitations" in result


def test_paired_sku_bootstrap_uncertainty_contract():
    # Case 1: Mixed positive and negative SKU diffs -> 95% CI includes 0 (uncertain)
    mixed_records = [
        {"sku": "A", "oof_days": 100, "sba_mae": 1.0, "rolling_30d_mae": 1.2, "sba_abs_err_sum": 100.0, "rolling_30d_abs_err_sum": 120.0},
        {"sku": "B", "oof_days": 100, "sba_mae": 1.5, "rolling_30d_mae": 1.2, "sba_abs_err_sum": 150.0, "rolling_30d_abs_err_sum": 120.0},
        {"sku": "C", "oof_days": 100, "sba_mae": 1.1, "rolling_30d_mae": 1.2, "sba_abs_err_sum": 110.0, "rolling_30d_abs_err_sum": 120.0},
        {"sku": "D", "oof_days": 100, "sba_mae": 1.3, "rolling_30d_mae": 1.2, "sba_abs_err_sum": 130.0, "rolling_30d_abs_err_sum": 120.0},
    ]
    unc_mixed = compute_paired_sku_bootstrap_uncertainty(mixed_records, n_bootstrap=1000, seed=42)
    assert unc_mixed["mean_ci95_includes_zero"] is True
    assert unc_mixed["mean_paired_mae_diff_ci95"][0] <= 0.0 <= unc_mixed["mean_paired_mae_diff_ci95"][1]
    assert "includes 0" in unc_mixed["verdict"]

    # Case 2: Consistent SBA wins across SKUs -> CI strictly < 0
    sba_better_records = [
        {"sku": f"S{i}", "oof_days": 50, "sba_mae": 0.8, "rolling_30d_mae": 1.2, "sba_abs_err_sum": 40.0, "rolling_30d_abs_err_sum": 60.0}
        for i in range(6)
    ]
    unc_better = compute_paired_sku_bootstrap_uncertainty(sba_better_records, n_bootstrap=1000, seed=42)
    assert unc_better["mean_ci95_includes_zero"] is False
    assert unc_better["mean_paired_mae_diff"] == pytest.approx(-0.4)
    assert unc_better["mean_paired_mae_diff_ci95"][1] < 0.0


def test_markdown_report_matches_benchmark_json_result():
    from run_external_benchmark import _render_markdown_report

    raw_df = _make_sample_dataco_df()
    result = run_dataco_sku_benchmark(
        raw_df=raw_df,
        min_active_days=20,
        n_folds=4,
        min_train_fraction=0.5,
        sba_alpha=0.1,
        dataset_label="SyntheticUnitFixture.csv",
        dataset_sha256="deadbeef1234",
        n_bootstrap=500,
    )
    md = _render_markdown_report(result)
    assert "deadbeef1234" in md
    assert "EXTERNAL_PUBLIC_BENCHMARK" in md
    assert "order-demand proxy" in md
    for fold in result["folds"]:
        assert fold["test_date_range"][0] in md
        assert fold["test_date_range"][1] in md
        assert f"{fold['metrics']['Croston_SBA']['mae']:.4f}" in md
        assert f"{fold['metrics']['Baseline_Rolling_30d']['mae']:.4f}" in md
    for sku_row in result["per_sku_metrics"]:
        assert sku_row["sku"] in md
        assert f"{sku_row['sba_mae']:.4f}" in md
        assert f"{sku_row['rolling_30d_mae']:.4f}" in md
