from __future__ import annotations

import argparse
import os
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from app.movement_provenance import export_real_operational_training_df
from app.sku_demand_features import (
    aggregate_production_issue_daily_demand,
    build_sku_past_only_features,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL_PATH = os.path.join(BASE_DIR, "models", "sku_demand_forecaster.joblib")

FEATURE_COLS = [
    "sku_encoded",
    "day_of_week",
    "month",
    "is_weekend",
    "is_quarter_end",
    "prev_recorded_demand",
    "days_since_prev_record",
    "is_exact_prev_day",
    "prev_7_obs_mean",
    "prev_30_obs_mean",
    "rolling_7d_avg",
    "rolling_30d_avg",
]
TARGET_COL = "daily_demand"


def _prepare_model_matrix(feat_df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepares past-only feature columns for model training/inference without
    using any current-day or future-day demand values.
    """
    X = feat_df.copy()
    if "days_since_prev_record" in X.columns:
        X["days_since_prev_record"] = X["days_since_prev_record"].fillna(1.0)
    if "prev_7_obs_mean" in X.columns:
        X["prev_7_obs_mean"] = X["prev_7_obs_mean"].fillna(X["prev_recorded_demand"])
    if "prev_30_obs_mean" in X.columns:
        X["prev_30_obs_mean"] = X["prev_30_obs_mean"].fillna(X["prev_7_obs_mean"])
    if "rolling_7d_avg" in X.columns:
        X["rolling_7d_avg"] = X["rolling_7d_avg"].fillna(X["prev_7_obs_mean"])
    if "rolling_30d_avg" in X.columns:
        X["rolling_30d_avg"] = X["rolling_30d_avg"].fillna(X["prev_30_obs_mean"])

    for col in FEATURE_COLS:
        if col not in X.columns:
            X[col] = 0.0
        X[col] = X[col].fillna(0.0)

    return X[FEATURE_COLS]


def _get_7d_baseline_predictions(feat_df: pd.DataFrame) -> np.ndarray:
    """
    7-day moving average baseline using strictly prior demand for each row's SKU.
    Prefers calendar-window `rolling_7d_avg`, falling back to `prev_7_obs_mean` and `prev_recorded_demand`.
    """
    base = feat_df["rolling_7d_avg"]
    if "prev_7_obs_mean" in feat_df.columns:
        base = base.fillna(feat_df["prev_7_obs_mean"])
    if "prev_recorded_demand" in feat_df.columns:
        base = base.fillna(feat_df["prev_recorded_demand"])
    return base.fillna(0.0).astype(float).to_numpy()


def chronological_date_split(
    feat_df: pd.DataFrame,
    test_date_fraction: float = 0.2,
    min_test_dates: int = 1,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Splits chronologically by unique `demand_date` (never shuffling and never splitting
    different SKUs on the same test date across train and test).
    """
    if not (0.05 <= test_date_fraction <= 0.5):
        raise ValueError("test_date_fraction must be between 0.05 and 0.5.")

    ordered = feat_df.sort_values(["demand_date", "sku"]).reset_index(drop=True)
    unique_dates = sorted(ordered["demand_date"].unique())
    if len(unique_dates) < 3:
        raise ValueError(
            f"Need at least 3 distinct demand dates with prior history for a time split; found {len(unique_dates)}."
        )

    n_test_dates = max(min_test_dates, int(round(len(unique_dates) * test_date_fraction)))
    n_test_dates = min(n_test_dates, len(unique_dates) - 1)
    split_idx = len(unique_dates) - n_test_dates
    cutoff_date = unique_dates[split_idx]

    train_df = ordered[ordered["demand_date"] < cutoff_date].copy()
    test_df = ordered[ordered["demand_date"] >= cutoff_date].copy()

    if train_df.empty or test_df.empty:
        raise ValueError("Chronological date split produced an empty train or test set.")

    return train_df.reset_index(drop=True), test_df.reset_index(drop=True)


def load_movements_from_csv(csv_path: str) -> pd.DataFrame:
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Movements CSV not found at: {csv_path}")
    return pd.read_csv(csv_path)


def load_movements_from_postgres(
    host: str = "localhost",
    port: int = 5432,
    dbname: str = "procureai_db",
    user: str = "procure_admin",
    password: str = "procure_secret_password",
    sku: Optional[str] = None,
) -> pd.DataFrame:
    import psycopg2  # imported lazily so CSV mode does not require psycopg2

    conn = psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)
    try:
        base_sql = (
            "SELECT sku, movement_type, quantity_delta, stock_after, reference_code, reason, "
            "data_provenance, movement_date, created_at "
            "FROM inventory_movements "
            "WHERE data_provenance = 'REAL_OPERATIONAL' AND movement_type = 'PRODUCTION_ISSUE' "
        )
        if sku:
            query = base_sql + "AND sku = %s ORDER BY movement_date, created_at, id"
            return pd.read_sql_query(query, conn, params=(sku,))
        query = base_sql + "ORDER BY movement_date, created_at, id"
        return pd.read_sql_query(query, conn)
    finally:
        conn.close()


def train_and_evaluate_sku_model(
    movements_df: pd.DataFrame,
    sku_filter: Optional[str] = None,
    test_date_fraction: float = 0.2,
    model_output_path: str = DEFAULT_MODEL_PATH,
) -> dict:
    # Gate strictly to REAL_OPERATIONAL PRODUCTION_ISSUE rows; never train on synthetic/manual test rows.
    df_src = export_real_operational_training_df(movements_df, sku=sku_filter)
    if df_src.empty:
        raise ValueError(
            "No REAL_OPERATIONAL PRODUCTION_ISSUE records found for training. "
            "Training is gated until genuine operational history is collected."
        )

    daily_df = aggregate_production_issue_daily_demand(df_src)
    if daily_df.empty:
        raise ValueError("No REAL_OPERATIONAL PRODUCTION_ISSUE daily demand records found for training.")

    feat_df, sku_map = build_sku_past_only_features(daily_df, drop_rows_without_prior_history=True)
    if len(feat_df) < 3:
        raise ValueError(
            f"Insufficient feature rows with prior history ({len(feat_df)}) to train and evaluate on later dates."
        )

    train_df, test_df = chronological_date_split(feat_df, test_date_fraction=test_date_fraction)

    X_train = _prepare_model_matrix(train_df)
    y_train = train_df[TARGET_COL].astype(float).to_numpy()
    X_test = _prepare_model_matrix(test_df)
    y_test = test_df[TARGET_COL].astype(float).to_numpy()

    model = RandomForestRegressor(
        n_estimators=150,
        max_depth=8,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    model_preds = np.clip(model.predict(X_test), 0.0, None)
    baseline_preds = np.clip(_get_7d_baseline_predictions(test_df), 0.0, None)

    model_mae = float(mean_absolute_error(y_test, model_preds))
    model_rmse = float(root_mean_squared_error(y_test, model_preds))
    baseline_mae = float(mean_absolute_error(y_test, baseline_preds))
    baseline_rmse = float(root_mean_squared_error(y_test, baseline_preds))

    total_feature_rows = int(len(feat_df))
    synthetic_rows = int(feat_df["has_synthetic_rows"].sum()) if "has_synthetic_rows" in feat_df.columns else 0
    has_synthetic = bool(synthetic_rows > 0)

    caveats: list[str] = []
    if has_synthetic:
        caveats.append(
            f"Evaluation includes synthetic demo history ({synthetic_rows}/{total_feature_rows} feature rows marked synthetic); not proven real-world factory accuracy."
        )
    if total_feature_rows < 60 or len(test_df) < 10:
        caveats.append(
            f"Small evaluation sample ({total_feature_rows} total feature rows, n_test={len(test_df)}); treat metrics as preliminary pipeline verification."
        )

    summary = {
        "skus_evaluated": sorted(test_df["sku"].unique().tolist()),
        "sku_map": sku_map,
        "train_rows": int(len(train_df)),
        "n_test": int(len(test_df)),
        "synthetic_row_count": synthetic_rows,
        "has_synthetic_rows": has_synthetic,
        "train_date_range": [
            str(pd.Timestamp(train_df["demand_date"].min()).date()),
            str(pd.Timestamp(train_df["demand_date"].max()).date()),
        ],
        "test_date_range": [
            str(pd.Timestamp(test_df["demand_date"].min()).date()),
            str(pd.Timestamp(test_df["demand_date"].max()).date()),
        ],
        "model_mae": round(model_mae, 4),
        "model_rmse": round(model_rmse, 4),
        "baseline_7d_mae": round(baseline_mae, 4),
        "baseline_7d_rmse": round(baseline_rmse, 4),
        "beats_7d_baseline_mae": bool(model_mae < baseline_mae),
        "beats_7d_baseline_rmse": bool(model_rmse < baseline_rmse),
        "caveats": caveats,
    }

    os.makedirs(os.path.dirname(model_output_path), exist_ok=True)
    artifact = {
        "model": model,
        "feature_cols": FEATURE_COLS,
        "sku_map": sku_map,
        "evaluation": summary,
        "dataset_source": "PostgreSQL procureai_db inventory_movements (PRODUCTION_ISSUE ledger)",
    }
    joblib.dump(artifact, model_output_path)

    print("\n=== SKU-Specific Demand Model Evaluation (Chronological Holdout) ===")
    print(f"SKUs evaluated:       {', '.join(summary['skus_evaluated'])}")
    print(f"Train / Test rows:    {summary['train_rows']} / {summary['n_test']} (n_test={summary['n_test']})")
    print(f"Train date range:     {summary['train_date_range'][0]} -> {summary['train_date_range'][1]}")
    print(f"Test date range:      {summary['test_date_range'][0]} -> {summary['test_date_range'][1]}")
    print(f"Synthetic rows:       {synthetic_rows}/{total_feature_rows} (has_synthetic_rows={has_synthetic})")
    print(f"Model MAE / RMSE:     {summary['model_mae']:.4f} / {summary['model_rmse']:.4f} units/day")
    print(f"7-Day Base MAE/RMSE:  {summary['baseline_7d_mae']:.4f} / {summary['baseline_7d_rmse']:.4f} units/day")
    print(f"Beats 7d MAE / RMSE:  {summary['beats_7d_baseline_mae']} / {summary['beats_7d_baseline_rmse']}")
    for c in caveats:
        print(f"[CAVEAT] {c}")
    print(f"[SAVED] Artifact written -> {model_output_path}\n")

    return summary


def main():
    parser = argparse.ArgumentParser(description="Train & evaluate SKU-specific daily demand model.")
    parser.add_argument("--csv", type=str, default=None, help="Path to exported inventory_movements CSV.")
    parser.add_argument("--sku", type=str, default="BAT-LI-65WH", help="Optional SKU filter (default: BAT-LI-65WH).")
    parser.add_argument("--all-skus", action="store_true", help="Train across all SKUs in the ledger instead of --sku.")
    parser.add_argument("--test-fraction", type=float, default=0.2, help="Fraction of latest dates held out for test.")
    parser.add_argument("--out", type=str, default=DEFAULT_MODEL_PATH, help="Output .joblib artifact path.")
    args = parser.parse_args()

    sku_arg = None if args.all_skus else args.sku
    if args.csv:
        movements_df = load_movements_from_csv(args.csv)
    else:
        movements_df = load_movements_from_postgres(sku=sku_arg)

    train_and_evaluate_sku_model(
        movements_df=movements_df,
        sku_filter=sku_arg,
        test_date_fraction=args.test_fraction,
        model_output_path=args.out,
    )


if __name__ == "__main__":
    main()