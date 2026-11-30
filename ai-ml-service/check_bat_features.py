import pandas as pd
from app.sku_demand_features import (
    aggregate_production_issue_daily_demand,
    build_sku_past_only_features,
)

df_raw = pd.read_csv("bat_movements.csv")
daily = aggregate_production_issue_daily_demand(df_raw)
feats, _ = build_sku_past_only_features(daily)
print("Daily rows:", len(daily), "| Feature rows (with prior history):", len(feats))
cols = [
    "demand_date",
    "sku",
    "daily_demand",
    "days_since_prev_record",
    "is_exact_prev_day",
    "prev_recorded_demand",
    "lag_1d",
    "rolling_7d_avg",
    "has_synthetic_rows",
]
print(feats[cols].tail(10).to_string(index=False))
