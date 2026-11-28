import numpy as np
import pandas as pd


def evaluate_chronological_split(df: pd.DataFrame, date_col: str, target_col: str, split_ratio: float = 0.8):
    """
    Evaluates a time-ordered demand series using a chronological split (no shuffling)
    against a simple previous-value baseline. Returns computed MAE and WAPE metrics.
    """
    if not (0.0 < split_ratio < 1.0):
        raise ValueError("split_ratio must be between 0 and 1 (exclusive).")
    if len(df) < 2:
        raise ValueError("At least 2 chronological observations are required for evaluation.")

    ordered = df.sort_values(by=date_col).reset_index(drop=True)
    split_idx = max(1, min(len(ordered) - 1, int(len(ordered) * split_ratio)))
    test_df = ordered.iloc[split_idx:].copy()

    actuals = test_df[target_col].astype(float).to_numpy()
    # Simple baseline: prior observation / recent level shifted by 1 period
    all_vals = ordered[target_col].astype(float).to_numpy()
    baseline_preds = np.array([all_vals[max(0, i - 1)] for i in range(split_idx, len(ordered))])

    mae = float(np.mean(np.abs(actuals - baseline_preds)))
    total_actual = float(np.sum(np.abs(actuals)))
    wape = float(np.sum(np.abs(actuals - baseline_preds)) / total_actual) if total_actual > 0 else 0.0

    return {
        "test_rows": len(test_df),
        "baseline_mae": round(mae, 4),
        "baseline_wape": round(wape, 4),
    }