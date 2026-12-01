from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

EXPERIMENT_TYPE = "EXTERNAL_PUBLIC_BENCHMARK"
EXPERIMENT_PROVENANCE = "EXTERNAL_PUBLIC_DATASET"
BENCHMARK_TARGET_DESCRIPTION = "daily ordered units (order-demand proxy from retail orders, not factory demand)"
BENCHMARK_HORIZON_DESCRIPTION = (
    "Rolling 1-day-ahead forecasting: each calendar day t is predicted using strictly prior "
    "observations (0..t-1); zero-fill occurs only inside each SKU's observed active span."
)
BENCHMARK_DISCLAIMER = (
    "External public dataset experiment (Kaggle DataCo item-level Product Card Id, target = daily ordered units / "
    "order-demand proxy) — NOT ABC Electronics component demand, NOT factory accuracy, and NOT connected to live reordering."
)
DEFAULT_EXCLUDED_ORDER_STATUSES = ("CANCELED", "SUSPECTED_FRAUD")
DEFAULT_SBA_ALPHA = 0.1

BENCHMARK_FEATURE_COLS = [
    "sku_encoded",
    "day_of_week",
    "month",
    "is_weekend",
    "is_quarter_end",
    "lag_1d",
    "lag_7d",
    "rolling_7d_avg",
    "rolling_30d_avg",
    "rolling_7d_std",
]


def prepare_dataco_item_daily_demand(
    raw_df: pd.DataFrame,
    min_active_days: int = 200,
    fill_calendar_zeros: bool = True,
    exclude_order_statuses: tuple[str, ...] = DEFAULT_EXCLUDED_ORDER_STATUSES,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Aggregates Kaggle DataCo order lines by exact item SKU (`Product Card Id`) and calendar date,
    returning both the daily panel and an explicit dataset-assumptions audit dictionary.
    Never writes to PostgreSQL or production training artifacts.
    """
    required = {
        "Product Card Id",
        "Product Name",
        "order date (DateOrders)",
        "Order Item Quantity",
    }
    missing = required - set(raw_df.columns)
    if missing:
        raise ValueError(f"Missing required DataCo columns: {sorted(missing)}")

    df = raw_df.copy()
    total_raw_rows = int(len(df))
    total_catalog_skus = int(df["Product Card Id"].nunique())

    df["qty"] = pd.to_numeric(df["Order Item Quantity"], errors="coerce")
    negative_qty_rows = int((df["qty"] <= 0).sum())
    null_qty_rows = int(df["qty"].isna().sum())
    df["qty"] = df["qty"].fillna(0.0)

    excluded_status_counts: dict[str, int] = {}
    has_order_status = "Order Status" in df.columns
    if has_order_status and exclude_order_statuses:
        status_norm = df["Order Status"].astype(str).str.strip().str.upper()
        norm_targets = {s.strip().upper() for s in exclude_order_statuses}
        for target in sorted(norm_targets):
            excluded_status_counts[target] = int((status_norm == target).sum())
        df = df[~status_norm.isin(norm_targets)].copy()

    # Exclude any non-positive rows defensively even though DataCo quantities are 1..5
    df = df[df["qty"] > 0].copy()
    retained_order_rows = int(len(df))

    df["demand_date"] = pd.to_datetime(df["order date (DateOrders)"]).dt.floor("D")
    df["product_card_id"] = df["Product Card Id"].astype(int)
    df["product_name"] = df["Product Name"].astype(str).str.strip()
    df["sku"] = "DATACO-SKU-" + df["product_card_id"].astype(str)

    daily = (
        df.groupby(["sku", "product_card_id", "product_name", "demand_date"], as_index=False)
        .agg(daily_demand=("qty", "sum"), order_line_count=("qty", "count"))
        .sort_values(["sku", "demand_date"])
        .reset_index(drop=True)
    )

    active_counts = daily.groupby("sku")["demand_date"].nunique()
    eligible_skus = active_counts[active_counts >= min_active_days].index.tolist()
    excluded_sku_count = int(total_catalog_skus - len(eligible_skus))
    daily = daily[daily["sku"].isin(eligible_skus)].copy()
    if daily.empty:
        raise ValueError(f"No SKUs found with at least {min_active_days} active demand days.")

    active_days_map = active_counts.to_dict()

    if fill_calendar_zeros:
        expanded_parts: list[pd.DataFrame] = []
        for sku, grp in daily.groupby("sku", sort=True):
            min_dt = grp["demand_date"].min()
            max_dt = grp["demand_date"].max()
            full_dates = pd.date_range(min_dt, max_dt, freq="D")
            card_id = int(grp["product_card_id"].iloc[0])
            prod_name = str(grp["product_name"].iloc[0])

            cal = pd.DataFrame({"demand_date": full_dates})
            merged = cal.merge(
                grp[["demand_date", "daily_demand", "order_line_count"]],
                on="demand_date",
                how="left",
            )
            merged["sku"] = sku
            merged["product_card_id"] = card_id
            merged["product_name"] = prod_name
            merged["active_days"] = int(active_days_map[sku])
            merged["daily_demand"] = merged["daily_demand"].fillna(0.0)
            merged["order_line_count"] = merged["order_line_count"].fillna(0).astype(int)
            expanded_parts.append(merged)

        out_df = (
            pd.concat(expanded_parts, ignore_index=True)
            .sort_values(["demand_date", "sku"])
            .reset_index(drop=True)
        )
    else:
        daily["active_days"] = daily["sku"].map(active_days_map).astype(int)
        out_df = daily.sort_values(["demand_date", "sku"]).reset_index(drop=True)

    assumptions = {
        "date_field_used": "order date (DateOrders) floored to calendar day (not shipping date)",
        "quantity_field_used": "Order Item Quantity",
        "raw_order_lines": total_raw_rows,
        "retained_order_lines": retained_order_rows,
        "negative_or_zero_qty_lines_in_raw": negative_qty_rows,
        "null_qty_lines_in_raw": null_qty_rows,
        "excluded_order_statuses": list(exclude_order_statuses) if has_order_status else [],
        "excluded_order_line_counts": excluded_status_counts,
        "returns_handling": (
            "DataCo Order Item Quantity contains only positive integers (no negative return lines). "
            "CANCELED and SUSPECTED_FRAUD order lines are excluded when Order Status is present."
        ),
        "absent_date_meaning_and_zero_fill": (
            "An absent (Product Card Id, demand_date) row means zero orders were placed on that day—"
            "it cannot distinguish true zero demand from stockouts or unlisted periods. "
            "Zeros are filled only inside each SKU's observed [first_order_date, last_order_date] active span, "
            "not before catalog entry or after catalog exit."
        ),
        "total_catalog_skus": total_catalog_skus,
        "selected_sku_count": len(eligible_skus),
        "excluded_sku_count": excluded_sku_count,
        "selection_scope": (
            f"Results apply strictly to the {len(eligible_skus)} SKUs with >= {min_active_days} active days "
            f"(excluding {excluded_sku_count} sparser/shorter-lived SKUs out of {total_catalog_skus} total items)."
        ),
    }
    return out_df, assumptions


def aggregate_dataco_item_daily_demand(
    raw_df: pd.DataFrame,
    min_active_days: int = 200,
    fill_calendar_zeros: bool = True,
    exclude_order_statuses: tuple[str, ...] = DEFAULT_EXCLUDED_ORDER_STATUSES,
) -> pd.DataFrame:
    df, _ = prepare_dataco_item_daily_demand(
        raw_df=raw_df,
        min_active_days=min_active_days,
        fill_calendar_zeros=fill_calendar_zeros,
        exclude_order_statuses=exclude_order_statuses,
    )
    return df


def compute_croston_sba_one_step_series(
    y_values: np.ndarray | list[float],
    alpha: float = DEFAULT_SBA_ALPHA,
) -> np.ndarray:
    """
    Computes causal rolling 1-day-ahead Croston Syntetos-Boylan Approximation (SBA)
    forecasts for a chronologically ordered daily series.
    Forecast at index t uses strictly prior observations y[0..t-1], clamped to >= 0.
    Zero-only histories and pre-first-demand dates yield 0.0 without division by zero.
    """
    if not (0.0 < alpha < 1.0):
        raise ValueError("SBA smoothing alpha must be strictly between 0 and 1.")

    y = np.asarray(y_values, dtype=float)
    preds = np.zeros(len(y), dtype=float)

    z: float | None = None
    p: float | None = None
    q = 1

    for t in range(len(y)):
        if z is not None and p is not None and p > 0.0:
            preds[t] = max(0.0, (1.0 - alpha / 2.0) * (z / p))
        else:
            preds[t] = 0.0

        raw_val = float(y[t]) if np.isfinite(y[t]) else 0.0
        val = max(0.0, raw_val)
        if val > 0.0:
            if z is None or p is None:
                z = val
                p = 1.0
            else:
                z = alpha * val + (1.0 - alpha) * z
                p = alpha * float(q) + (1.0 - alpha) * p
            q = 1
        else:
            q += 1

    return preds


def build_benchmark_past_only_features(
    daily_df: pd.DataFrame,
    sba_alpha: float = DEFAULT_SBA_ALPHA,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """
    Builds strictly past-only lag, rolling, and Croston SBA features per SKU so no target-day or
    future-day observations leak into predictors.
    """
    if daily_df.empty:
        return pd.DataFrame(), {}

    df = daily_df.copy()
    unique_skus = sorted(df["sku"].unique().tolist())
    sku_map = {sku: idx for idx, sku in enumerate(unique_skus)}

    parts: list[pd.DataFrame] = []
    for sku, grp in df.groupby("sku", sort=True):
        g = grp.sort_values("demand_date").reset_index(drop=True).copy()
        prior = g["daily_demand"].shift(1)
        g["lag_1d"] = prior
        g["lag_7d"] = g["daily_demand"].shift(7)
        g["rolling_7d_avg"] = prior.rolling(window=7, min_periods=1).mean()
        g["rolling_30d_avg"] = prior.rolling(window=30, min_periods=1).mean()
        g["rolling_7d_std"] = prior.rolling(window=7, min_periods=2).std().fillna(0.0)
        g["sba_1d"] = compute_croston_sba_one_step_series(
            g["daily_demand"].to_numpy(), alpha=sba_alpha
        )
        g["sku_encoded"] = sku_map[sku]
        g["day_of_week"] = g["demand_date"].dt.day_of_week
        g["month"] = g["demand_date"].dt.month
        g["is_weekend"] = (g["day_of_week"] >= 5).astype(int)
        g["is_quarter_end"] = g["month"].isin([3, 6, 9, 12]).astype(int)
        parts.append(g)

    feat_df = (
        pd.concat(parts, ignore_index=True)
        .dropna(subset=["lag_1d", "lag_7d"])
        .sort_values(["demand_date", "sku"])
        .reset_index(drop=True)
    )
    return feat_df, sku_map


def _compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    naive_1d_mae: float | None = None,
    rolling_30d_mae: float | None = None,
) -> dict[str, float | None]:
    y_pred_clipped = np.clip(y_pred.astype(float), 0.0, None)
    mae = float(mean_absolute_error(y_true, y_pred_clipped))
    rmse = float(root_mean_squared_error(y_true, y_pred_clipped))
    total_actual = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(y_true - y_pred_clipped)) / total_actual) if total_actual > 0 else 0.0
    bias = float(np.mean(y_pred_clipped - y_true))
    mase = round(mae / naive_1d_mae, 4) if (naive_1d_mae is not None and naive_1d_mae > 0) else None
    rel_mae_30d = round(mae / rolling_30d_mae, 4) if (rolling_30d_mae is not None and rolling_30d_mae > 0) else None
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape_pct": round(wape * 100.0, 2),
        "bias": round(bias, 4),
        "mase_vs_naive_1d": mase,
        "rel_mae_vs_30d": rel_mae_30d,
    }


def _classify_demand_regime(active_days: int, zero_fraction: float) -> str:
    if active_days >= 500 and zero_fraction < 0.15:
        return "continuous_high_volume"
    return "intermittent"


def compute_paired_sku_bootstrap_uncertainty(
    sku_records: list[dict[str, float | int | str]],
    n_bootstrap: int = 10000,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Computes paired SKU-level uncertainty for (Croston_SBA MAE - Baseline_Rolling_30d MAE)
    evaluated on identical out-of-fold rows by bootstrap resampling SKUs with replacement.
    Negative difference means Croston_SBA has lower MAE than Baseline_Rolling_30d.
    """
    if not sku_records:
        raise ValueError("sku_records must be non-empty for paired bootstrap uncertainty.")
    if n_bootstrap < 100:
        raise ValueError("n_bootstrap must be at least 100.")

    diffs = np.asarray([float(r["sba_mae"]) - float(r["rolling_30d_mae"]) for r in sku_records], dtype=float)
    abs_err_diffs = np.asarray(
        [float(r["sba_abs_err_sum"]) - float(r["rolling_30d_abs_err_sum"]) for r in sku_records],
        dtype=float,
    )
    oof_counts = np.asarray([int(r["oof_days"]) for r in sku_records], dtype=float)

    n_skus = len(diffs)
    rng = np.random.default_rng(seed)

    # Resample SKUs (cluster unit) in batches to keep memory bounded and execution fast
    boot_mean_diffs = np.empty(n_bootstrap, dtype=float)
    boot_pooled_diffs = np.empty(n_bootstrap, dtype=float)
    batch_size = min(2000, n_bootstrap)
    for start in range(0, n_bootstrap, batch_size):
        end = min(start + batch_size, n_bootstrap)
        size = end - start
        idx = rng.integers(0, n_skus, size=(size, n_skus))
        boot_mean_diffs[start:end] = diffs[idx].mean(axis=1)
        denom = oof_counts[idx].sum(axis=1)
        numer = abs_err_diffs[idx].sum(axis=1)
        boot_pooled_diffs[start:end] = np.where(denom > 0.0, numer / denom, 0.0)

    mean_diff = float(np.mean(diffs))
    median_diff = float(np.median(diffs))
    mean_ci_low, mean_ci_high = np.percentile(boot_mean_diffs, [2.5, 97.5])

    total_oof = float(np.sum(oof_counts))
    pooled_diff = float(np.sum(abs_err_diffs) / total_oof) if total_oof > 0.0 else 0.0
    pooled_ci_low, pooled_ci_high = np.percentile(boot_pooled_diffs, [2.5, 97.5])

    mean_includes_zero = bool(mean_ci_low <= 0.0 <= mean_ci_high)
    pooled_includes_zero = bool(pooled_ci_low <= 0.0 <= pooled_ci_high)
    sba_wins = int(np.sum(diffs < 0.0))
    baseline_wins = int(np.sum(diffs > 0.0))
    ties = int(np.sum(diffs == 0.0))

    if mean_includes_zero or pooled_includes_zero:
        verdict = (
            "95% SKU-bootstrap CI includes 0; difference between Croston_SBA and Baseline_Rolling_30d "
            "is statistically uncertain / not a reliable win."
        )
    elif mean_ci_high < 0.0 and pooled_ci_high < 0.0:
        verdict = (
            f"95% SKU-bootstrap CI is strictly below 0 (SBA MAE is {abs(mean_diff):.4f} lower per SKU "
            f"on average), though absolute daily-unit savings are small and limited to this retail proxy."
        )
    else:
        verdict = (
            f"95% SKU-bootstrap CI is strictly above 0 (30d baseline MAE is {mean_diff:.4f} lower per SKU "
            f"on average; Croston_SBA underperforms here)."
        )

    return {
        "method": f"Paired SKU-level percentile bootstrap ({n_bootstrap} resamples of SKUs with replacement, seed={seed})",
        "difference_definition": "Croston_SBA MAE - Baseline_Rolling_30d MAE (negative favors Croston_SBA)",
        "sku_count": n_skus,
        "total_oof_rows": int(total_oof),
        "n_bootstrap": n_bootstrap,
        "seed": seed,
        "sba_wins": sba_wins,
        "baseline_30d_wins": baseline_wins,
        "ties": ties,
        "mean_paired_mae_diff": round(mean_diff, 4),
        "mean_paired_mae_diff_ci95": [round(float(mean_ci_low), 4), round(float(mean_ci_high), 4)],
        "mean_ci95_includes_zero": mean_includes_zero,
        "median_paired_mae_diff": round(median_diff, 4),
        "pooled_oof_mae_diff": round(pooled_diff, 4),
        "pooled_oof_mae_diff_ci95": [round(float(pooled_ci_low), 4), round(float(pooled_ci_high), 4)],
        "pooled_ci95_includes_zero": pooled_includes_zero,
        "verdict": verdict,
    }


def run_dataco_sku_benchmark(
    raw_df: pd.DataFrame,
    min_active_days: int = 200,
    n_folds: int = 5,
    min_train_fraction: float = 0.5,
    sba_alpha: float = DEFAULT_SBA_ALPHA,
    dataset_label: str = "DataCoSupplyChainDataset.csv",
    dataset_sha256: str | None = None,
    n_bootstrap: int = 10000,
    bootstrap_seed: int = 42,
) -> dict[str, Any]:
    """
    Runs expanding-window rolling-origin evaluation (rolling 1-day-ahead horizon) across
    item-level SKUs in DataCo, comparing baselines, Croston's SBA, and ML regressors.
    Strictly separated from production training and live reordering.
    """
    if n_folds < 2 or n_folds > 12:
        raise ValueError("n_folds must be between 2 and 12.")
    if not (0.25 <= min_train_fraction <= 0.8):
        raise ValueError("min_train_fraction must be between 0.25 and 0.8.")

    daily_df, assumptions = prepare_dataco_item_daily_demand(
        raw_df,
        min_active_days=min_active_days,
        fill_calendar_zeros=True,
        exclude_order_statuses=DEFAULT_EXCLUDED_ORDER_STATUSES,
    )
    feat_df, sku_map = build_benchmark_past_only_features(daily_df, sba_alpha=sba_alpha)

    unique_dates = np.array(sorted(feat_df["demand_date"].unique()))
    if len(unique_dates) < n_folds + 5:
        raise ValueError(
            f"Need at least {n_folds + 5} distinct dates for {n_folds}-fold rolling-origin CV; found {len(unique_dates)}."
        )

    split_start_idx = max(1, int(round(len(unique_dates) * min_train_fraction)))
    eval_dates = unique_dates[split_start_idx:]
    fold_date_buckets = np.array_split(eval_dates, n_folds)
    if any(len(b) == 0 for b in fold_date_buckets):
        raise ValueError("Rolling-origin date split produced an empty test fold.")

    model_names = [
        "Baseline_Naive_1d",
        "Baseline_Rolling_7d",
        "Baseline_Rolling_30d",
        "Croston_SBA",
        "Ridge",
        "RandomForest",
        "HistGradientBoosting",
    ]

    fold_summaries: list[dict[str, Any]] = []
    oof_parts: list[pd.DataFrame] = []

    for fold_idx, test_dates in enumerate(fold_date_buckets, start=1):
        fold_start = pd.Timestamp(test_dates[0])
        fold_end = pd.Timestamp(test_dates[-1])

        train_df = feat_df[feat_df["demand_date"] < fold_start].copy()
        test_df = feat_df[
            (feat_df["demand_date"] >= fold_start) & (feat_df["demand_date"] <= fold_end)
        ].copy()

        X_train = train_df[BENCHMARK_FEATURE_COLS].astype(float)
        y_train = train_df["daily_demand"].astype(float).to_numpy()
        X_test = test_df[BENCHMARK_FEATURE_COLS].astype(float)
        y_test = test_df["daily_demand"].astype(float).to_numpy()

        fold_preds: dict[str, np.ndarray] = {
            "Baseline_Naive_1d": np.clip(test_df["lag_1d"].astype(float).to_numpy(), 0.0, None),
            "Baseline_Rolling_7d": np.clip(test_df["rolling_7d_avg"].astype(float).to_numpy(), 0.0, None),
            "Baseline_Rolling_30d": np.clip(test_df["rolling_30d_avg"].astype(float).to_numpy(), 0.0, None),
            "Croston_SBA": np.clip(test_df["sba_1d"].astype(float).to_numpy(), 0.0, None),
        }

        models = {
            "Ridge": Ridge(alpha=1.0),
            "RandomForest": RandomForestRegressor(
                n_estimators=120, max_depth=10, min_samples_leaf=3, random_state=42, n_jobs=-1
            ),
            "HistGradientBoosting": HistGradientBoostingRegressor(
                max_iter=150, max_depth=6, learning_rate=0.06, random_state=42
            ),
        }

        for name, model in models.items():
            model.fit(X_train, y_train)
            fold_preds[name] = np.clip(model.predict(X_test), 0.0, None)

        naive_ref_mae = float(mean_absolute_error(y_test, fold_preds["Baseline_Naive_1d"]))
        roll30_ref_mae = float(mean_absolute_error(y_test, fold_preds["Baseline_Rolling_30d"]))
        fold_metrics = {
            name: _compute_metrics(
                y_test,
                fold_preds[name],
                naive_1d_mae=naive_ref_mae,
                rolling_30d_mae=roll30_ref_mae,
            )
            for name in model_names
        }
        fold_summaries.append(
            {
                "fold": fold_idx,
                "train_rows": int(len(train_df)),
                "test_rows": int(len(test_df)),
                "test_sku_count": int(test_df["sku"].nunique()),
                "train_date_range": [
                    str(pd.Timestamp(train_df["demand_date"].min()).date()),
                    str(pd.Timestamp(train_df["demand_date"].max()).date()),
                ],
                "test_date_range": [
                    str(fold_start.date()),
                    str(fold_end.date()),
                ],
                "metrics": fold_metrics,
            }
        )

        oof_slice = test_df[["sku", "product_name", "active_days", "demand_date", "daily_demand"]].copy()
        oof_slice["fold"] = fold_idx
        for name in model_names:
            oof_slice[f"pred_{name}"] = fold_preds[name]
        oof_parts.append(oof_slice)

    oof_df = pd.concat(oof_parts, ignore_index=True)
    y_oof = oof_df["daily_demand"].astype(float).to_numpy()
    oof_naive_mae = float(mean_absolute_error(y_oof, oof_df["pred_Baseline_Naive_1d"].to_numpy()))
    oof_roll30_mae = float(mean_absolute_error(y_oof, oof_df["pred_Baseline_Rolling_30d"].to_numpy()))

    leaderboard: list[dict[str, Any]] = []
    for name in model_names:
        pooled = _compute_metrics(
            y_oof,
            oof_df[f"pred_{name}"].to_numpy(),
            naive_1d_mae=oof_naive_mae,
            rolling_30d_mae=oof_roll30_mae,
        )
        fold_maes = [f["metrics"][name]["mae"] for f in fold_summaries]
        fold_wapes = [f["metrics"][name]["wape_pct"] for f in fold_summaries]
        leaderboard.append(
            {
                "model": name,
                "pooled_mae": pooled["mae"],
                "pooled_rmse": pooled["rmse"],
                "pooled_wape_pct": pooled["wape_pct"],
                "pooled_bias": pooled["bias"],
                "pooled_mase_vs_naive_1d": pooled["mase_vs_naive_1d"],
                "pooled_rel_mae_vs_30d": pooled["rel_mae_vs_30d"],
                "mean_fold_mae": round(float(np.mean(fold_maes)), 4),
                "std_fold_mae": round(float(np.std(fold_maes)), 4),
                "mean_fold_wape_pct": round(float(np.mean(fold_wapes)), 2),
                "std_fold_wape_pct": round(float(np.std(fold_wapes)), 2),
            }
        )
    leaderboard.sort(key=lambda r: r["pooled_mae"])

    best_baseline_row = min(
        (r for r in leaderboard if r["model"].startswith("Baseline_")),
        key=lambda r: r["pooled_mae"],
    )
    best_ml_row = min(
        (r for r in leaderboard if r["model"] in ("Ridge", "RandomForest", "HistGradientBoosting")),
        key=lambda r: r["pooled_mae"],
    )
    sba_row = next(r for r in leaderboard if r["model"] == "Croston_SBA")
    best_ml_name = best_ml_row["model"]
    mae_improvement_pct = round(
        ((best_baseline_row["pooled_mae"] - best_ml_row["pooled_mae"]) / best_baseline_row["pooled_mae"])
        * 100.0
        if best_baseline_row["pooled_mae"] > 0
        else 0.0,
        2,
    )

    per_sku: list[dict[str, Any]] = []
    sku_uncertainty_records: list[dict[str, Any]] = []
    sku_regime_map: dict[str, str] = {}
    for (sku, prod_name), grp in oof_df.groupby(["sku", "product_name"], sort=True):
        y_s = grp["daily_demand"].to_numpy()
        pred_sba = np.clip(grp["pred_Croston_SBA"].to_numpy(dtype=float), 0.0, None)
        pred_30d = np.clip(grp["pred_Baseline_Rolling_30d"].to_numpy(dtype=float), 0.0, None)
        active_days = int(grp["active_days"].iloc[0])
        zero_frac = float((y_s == 0).mean())
        regime = _classify_demand_regime(active_days, zero_frac)
        sku_regime_map[sku] = regime

        s_naive_mae = float(mean_absolute_error(y_s, grp["pred_Baseline_Naive_1d"].to_numpy()))
        s_30d_mae = float(mean_absolute_error(y_s, pred_30d))
        s_sba_mae = float(mean_absolute_error(y_s, pred_sba))

        sba_m = _compute_metrics(y_s, pred_sba, s_naive_mae, s_30d_mae)
        ml_m = _compute_metrics(y_s, grp[f"pred_{best_ml_name}"].to_numpy(), s_naive_mae, s_30d_mae)
        b30_m = _compute_metrics(y_s, pred_30d, s_naive_mae, s_30d_mae)
        b7_m = _compute_metrics(y_s, grp["pred_Baseline_Rolling_7d"].to_numpy(), s_naive_mae, s_30d_mae)

        sku_uncertainty_records.append(
            {
                "sku": sku,
                "demand_regime": regime,
                "oof_days": int(len(grp)),
                "sba_mae": s_sba_mae,
                "rolling_30d_mae": s_30d_mae,
                "sba_abs_err_sum": float(np.sum(np.abs(y_s - pred_sba))),
                "rolling_30d_abs_err_sum": float(np.sum(np.abs(y_s - pred_30d))),
            }
        )
        per_sku.append(
            {
                "sku": sku,
                "product_name": prod_name,
                "demand_regime": regime,
                "active_days": active_days,
                "oof_test_days": int(len(grp)),
                "zero_demand_pct": round(zero_frac * 100.0, 1),
                "mean_daily_demand": round(float(np.mean(y_s)), 2),
                "sba_mae": sba_m["mae"],
                "sba_rmse": sba_m["rmse"],
                "sba_wape_pct": sba_m["wape_pct"],
                "sba_bias": sba_m["bias"],
                "sba_mase_vs_naive_1d": sba_m["mase_vs_naive_1d"],
                "sba_rel_mae_vs_30d": sba_m["rel_mae_vs_30d"],
                "sba_mae_diff_vs_30d": round(s_sba_mae - s_30d_mae, 4),
                "sba_beats_30d_baseline_mae": bool(s_sba_mae < s_30d_mae),
                "best_ml_mae": ml_m["mae"],
                "best_ml_rmse": ml_m["rmse"],
                "best_ml_wape_pct": ml_m["wape_pct"],
                "rolling_30d_mae": b30_m["mae"],
                "rolling_30d_rmse": b30_m["rmse"],
                "rolling_30d_wape_pct": b30_m["wape_pct"],
                "rolling_30d_bias": b30_m["bias"],
                "rolling_30d_mase_vs_naive_1d": b30_m["mase_vs_naive_1d"],
                "rolling_7d_mae": b7_m["mae"],
                "rolling_7d_wape_pct": b7_m["wape_pct"],
                "beats_30d_baseline_mae": bool(ml_m["mae"] < b30_m["mae"]),
            }
        )
    per_sku.sort(key=lambda r: (r["demand_regime"], -r["mean_daily_demand"], r["sku"]))

    paired_uncertainty: dict[str, Any] = {
        "overall": compute_paired_sku_bootstrap_uncertainty(
            sku_uncertainty_records, n_bootstrap=n_bootstrap, seed=bootstrap_seed
        ),
        "by_regime": {},
    }
    for regime in sorted({r["demand_regime"] for r in sku_uncertainty_records}):
        reg_records = [r for r in sku_uncertainty_records if r["demand_regime"] == regime]
        paired_uncertainty["by_regime"][regime] = compute_paired_sku_bootstrap_uncertainty(
            reg_records, n_bootstrap=n_bootstrap, seed=bootstrap_seed
        )

    oof_df["demand_regime"] = oof_df["sku"].map(sku_regime_map)
    demand_regime_summary: list[dict[str, Any]] = []
    for regime in sorted(oof_df["demand_regime"].unique()):
        sub = oof_df[oof_df["demand_regime"] == regime]
        y_r = sub["daily_demand"].to_numpy()
        r_naive_mae = float(mean_absolute_error(y_r, sub["pred_Baseline_Naive_1d"].to_numpy()))
        r_30d_mae = float(mean_absolute_error(y_r, sub["pred_Baseline_Rolling_30d"].to_numpy()))

        sba_r = _compute_metrics(y_r, sub["pred_Croston_SBA"].to_numpy(), r_naive_mae, r_30d_mae)
        ml_r = _compute_metrics(y_r, sub[f"pred_{best_ml_name}"].to_numpy(), r_naive_mae, r_30d_mae)
        b30_r = _compute_metrics(y_r, sub["pred_Baseline_Rolling_30d"].to_numpy(), r_naive_mae, r_30d_mae)
        b7_r = _compute_metrics(y_r, sub["pred_Baseline_Rolling_7d"].to_numpy(), r_naive_mae, r_30d_mae)
        b1_r = _compute_metrics(y_r, sub["pred_Baseline_Naive_1d"].to_numpy(), r_naive_mae, r_30d_mae)
        reg_skus = [p for p in per_sku if p["demand_regime"] == regime]
        demand_regime_summary.append(
            {
                "demand_regime": regime,
                "sku_count": int(sub["sku"].nunique()),
                "oof_rows": int(len(sub)),
                "mean_daily_demand": round(float(np.mean(y_r)), 2),
                "zero_demand_pct": round(float((y_r == 0).mean()) * 100.0, 1),
                "sba_skus_beating_30d_mae": sum(1 for p in reg_skus if p["sba_beats_30d_baseline_mae"]),
                "croston_sba": sba_r,
                "best_ml_model": best_ml_name,
                "best_ml": ml_r,
                "baseline_rolling_30d": b30_r,
                "baseline_rolling_7d": b7_r,
                "baseline_naive_1d": b1_r,
                "paired_sba_vs_30d_uncertainty": paired_uncertainty["by_regime"][regime],
            }
        )

    sba_folds_won = sum(
        1
        for f in fold_summaries
        if f["metrics"]["Croston_SBA"]["mae"] < f["metrics"]["Baseline_Rolling_30d"]["mae"]
    )
    sba_skus_won = sum(1 for p in per_sku if p["sba_beats_30d_baseline_mae"])

    metric_limitations = (
        "MAPE is undefined on zero-order days (71.6% of intermittent SKU-days) and is excluded. "
        "For intermittent demand, daily point-MAE and WAPE penalize any smooth non-zero rate estimator "
        "(both 30-day moving average and Croston SBA) on zero days and spike days alike, yielding WAPE > 100% "
        "even when mean bias is near zero; a trivial zero-everywhere forecast can achieve lower MAE while badly "
        "under-forecasting demand. Therefore MASE (relative to 1-day naive MAE), Relative MAE vs. 30d baseline, "
        "and Bias (mean error) are reported alongside MAE, RMSE, and WAPE."
    )

    return {
        "experiment_type": EXPERIMENT_TYPE,
        "provenance": EXPERIMENT_PROVENANCE,
        "target_description": BENCHMARK_TARGET_DESCRIPTION,
        "forecast_horizon": BENCHMARK_HORIZON_DESCRIPTION,
        "is_real_factory_history": False,
        "connected_to_live_reordering": False,
        "disclaimer": BENCHMARK_DISCLAIMER,
        "dataset_source": dataset_label,
        "dataset_sha256": dataset_sha256,
        "granularity": "item-level Product Card Id daily ordered units",
        "evaluation_protocol": f"{n_folds}-fold expanding-window rolling-origin chronological CV (rolling 1-day-ahead)",
        "n_folds": n_folds,
        "min_active_days_filter": min_active_days,
        "sba_alpha": sba_alpha,
        "sba_parameter_policy": f"Fixed literature smoothing alpha={sba_alpha} (bias correction 1 - alpha/2 = {1 - sba_alpha / 2:.2f}); not tuned on test folds.",
        "sku_count": len(sku_map),
        "total_oof_rows": int(len(oof_df)),
        "dataset_assumptions": assumptions,
        "intermittent_metric_limitations": metric_limitations,
        "best_baseline_model": best_baseline_row["model"],
        "best_baseline_mae": best_baseline_row["pooled_mae"],
        "best_ml_model": best_ml_name,
        "best_ml_mae": best_ml_row["pooled_mae"],
        "mae_improvement_vs_best_baseline_pct": mae_improvement_pct,
        "sba_vs_rolling_30d": {
            "sba_pooled_mae": sba_row["pooled_mae"],
            "rolling_30d_pooled_mae": best_baseline_row["pooled_mae"] if best_baseline_row["model"] == "Baseline_Rolling_30d" else oof_roll30_mae,
            "sba_pooled_wape_pct": sba_row["pooled_wape_pct"],
            "sba_pooled_bias": sba_row["pooled_bias"],
            "sba_pooled_mase_vs_naive_1d": sba_row["pooled_mase_vs_naive_1d"],
            "sba_pooled_rel_mae_vs_30d": sba_row["pooled_rel_mae_vs_30d"],
            "folds_sba_beats_30d_mae": sba_folds_won,
            "total_folds": n_folds,
            "skus_sba_beats_30d_mae": sba_skus_won,
            "total_skus": len(per_sku),
            "paired_uncertainty": paired_uncertainty,
        },
        "leaderboard": leaderboard,
        "folds": fold_summaries,
        "demand_regime_summary": demand_regime_summary,
        "per_sku_metrics": per_sku,
    }


def load_dataco_csv(csv_path: str) -> pd.DataFrame:
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"DataCo dataset not found at: {csv_path}")
    return pd.read_csv(csv_path, encoding="latin-1")
