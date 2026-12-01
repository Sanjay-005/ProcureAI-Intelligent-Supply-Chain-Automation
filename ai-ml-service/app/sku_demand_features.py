from __future__ import annotations

from typing import Optional
import pandas as pd


SYNTHETIC_MARKERS = ("[SYNTHETIC_DEMO]", "SYNTHETIC", "SYN-WO-")


def is_synthetic_movement(reason: Optional[str], reference_code: Optional[str]) -> bool:
    combined = f"{reason or ''} {reference_code or ''}".upper()
    return any(marker in combined for marker in SYNTHETIC_MARKERS)


def aggregate_production_issue_daily_demand(movements_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregates daily demand strictly from PRODUCTION_ISSUE movements per SKU and date.
    Does NOT treat supplier receipts or adjustments as demand, and does NOT fabricate
    zero-demand rows for unrecorded calendar dates.
    """
    required = {"sku", "movement_type", "quantity_delta"}
    missing = required - set(movements_df.columns)
    if missing:
        raise ValueError(f"Missing required movement columns: {sorted(missing)}")
    if "movement_date" not in movements_df.columns and "created_at" not in movements_df.columns:
        raise ValueError("Missing required event date column: need 'movement_date' or 'created_at'")

    if movements_df.empty:
        return pd.DataFrame(
            columns=[
                "sku",
                "demand_date",
                "daily_demand",
                "issue_event_count",
                "has_synthetic_rows",
            ]
        )

    df = movements_df.copy()
    df["movement_type_norm"] = df["movement_type"].astype(str).str.strip().str.upper()
    issues_df = df[df["movement_type_norm"] == "PRODUCTION_ISSUE"].copy()

    if issues_df.empty:
        return pd.DataFrame(
            columns=[
                "sku",
                "demand_date",
                "daily_demand",
                "issue_event_count",
                "has_synthetic_rows",
            ]
        )

    issues_df["sku"] = issues_df["sku"].astype(str).str.strip()
    if "movement_date" in issues_df.columns:
        event_dates = pd.to_datetime(issues_df["movement_date"], format="ISO8601", errors="coerce").dt.floor("D")
        if "created_at" in issues_df.columns:
            created_dates = pd.to_datetime(issues_df["created_at"], format="ISO8601", errors="coerce").dt.floor("D")
            event_dates = event_dates.fillna(created_dates)
        issues_df["demand_date"] = event_dates
    else:
        issues_df["demand_date"] = pd.to_datetime(issues_df["created_at"], format="ISO8601").dt.floor("D")
    issues_df["abs_qty"] = issues_df["quantity_delta"].abs().astype(float)

    reasons = issues_df["reason"] if "reason" in issues_df.columns else pd.Series([None] * len(issues_df), index=issues_df.index)
    refs = issues_df["reference_code"] if "reference_code" in issues_df.columns else pd.Series([None] * len(issues_df), index=issues_df.index)
    provs = issues_df["data_provenance"] if "data_provenance" in issues_df.columns else pd.Series([None] * len(issues_df), index=issues_df.index)
    issues_df["is_synthetic"] = [
        (str(prov).strip().upper() == "SYNTHETIC_DEMO") or is_synthetic_movement(r, ref)
        for r, ref, prov in zip(reasons, refs, provs)
    ]

    daily = (
        issues_df.groupby(["sku", "demand_date"], as_index=False)
        .agg(
            daily_demand=("abs_qty", "sum"),
            issue_event_count=("abs_qty", "count"),
            has_synthetic_rows=("is_synthetic", "any"),
        )
        .sort_values(["sku", "demand_date"])
        .reset_index(drop=True)
    )
    return daily


def build_sku_past_only_features(
    daily_demand_df: pd.DataFrame,
    sku_map: Optional[dict[str, int]] = None,
    drop_rows_without_prior_history: bool = True,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """
    Builds leak-free past-only features per SKU for predicting `daily_demand` on `demand_date`.
    All lag and rolling aggregations are shifted strictly prior to `demand_date` within each SKU.
    Distinguishes prior observed records (which may span date gaps) from exact 1-day calendar continuity.
    """
    if daily_demand_df.empty:
        return pd.DataFrame(), sku_map or {}

    df = daily_demand_df.copy()
    df["sku"] = df["sku"].astype(str).str.strip()
    df["demand_date"] = pd.to_datetime(df["demand_date"], format="ISO8601").dt.floor("D")
    if "has_synthetic_rows" not in df.columns:
        df["has_synthetic_rows"] = False
    else:
        df["has_synthetic_rows"] = df["has_synthetic_rows"].fillna(False).astype(bool)

    if sku_map is None:
        unique_skus = sorted(df["sku"].unique().tolist())
        sku_map = {sku: idx for idx, sku in enumerate(unique_skus)}

    parts: list[pd.DataFrame] = []
    for sku, grp in df.groupby("sku", sort=True):
        g = grp.sort_values("demand_date").reset_index(drop=True).copy()

        prev_date = g["demand_date"].shift(1)
        g["days_since_prev_record"] = (g["demand_date"] - prev_date).dt.days
        g["is_exact_prev_day"] = (g["days_since_prev_record"] == 1).astype(int)

        # Prior observed consumption strictly before current demand_date (never includes current row's target)
        g["prev_recorded_demand"] = g["daily_demand"].shift(1)
        g["prev_7_obs_mean"] = (
            g["daily_demand"].shift(1).rolling(window=7, min_periods=1).mean()
        )
        g["prev_30_obs_mean"] = (
            g["daily_demand"].shift(1).rolling(window=30, min_periods=1).mean()
        )

        # Lag/rolling names aligned to exact calendar yesterday only when gap == 1 day;
        # otherwise NaN so sparse dates are not mislabeled as yesterday's demand.
        g["lag_1d"] = g["prev_recorded_demand"].where(g["days_since_prev_record"] == 1)

        # True calendar-day 7d/30d lookback (strictly prior to demand_date) using date index
        indexed = g.set_index("demand_date").sort_index()
        cal_7d_vals: list[Optional[float]] = []
        cal_30d_vals: list[Optional[float]] = []
        for dt in indexed.index:
            win_7_start = dt - pd.Timedelta(days=7)
            win_30_start = dt - pd.Timedelta(days=30)
            prior_mask = (indexed.index < dt)
            s7 = indexed.loc[prior_mask & (indexed.index >= win_7_start), "daily_demand"]
            s30 = indexed.loc[prior_mask & (indexed.index >= win_30_start), "daily_demand"]
            cal_7d_vals.append(float(s7.mean()) if len(s7) > 0 else None)
            cal_30d_vals.append(float(s30.mean()) if len(s30) > 0 else None)

        g["rolling_7d_avg"] = cal_7d_vals
        g["rolling_30d_avg"] = cal_30d_vals

        g["sku_encoded"] = sku_map.get(sku, -1)
        g["day_of_week"] = g["demand_date"].dt.dayofweek
        g["month"] = g["demand_date"].dt.month
        g["is_weekend"] = (g["day_of_week"] >= 5).astype(int)
        g["is_quarter_end"] = g["month"].isin([3, 6, 9, 12]).astype(int)

        parts.append(g)

    out = pd.concat(parts, ignore_index=True).sort_values(["demand_date", "sku"]).reset_index(drop=True)
    if drop_rows_without_prior_history:
        out = out.dropna(subset=["prev_recorded_demand"]).reset_index(drop=True)
    return out, sku_map