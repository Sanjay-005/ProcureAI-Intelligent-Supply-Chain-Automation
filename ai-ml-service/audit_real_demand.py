from __future__ import annotations

import os
import pandas as pd

from app.ledger_db import export_movements_csv_from_postgres, load_movements_from_postgres
from app.movement_provenance import (
    PROVENANCE_MANUAL_TEST,
    PROVENANCE_REAL,
    PROVENANCE_SYNTHETIC,
    attach_movement_provenance,
    export_real_operational_training_df,
)
from app.sku_demand_features import aggregate_production_issue_daily_demand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

df = attach_movement_provenance(load_movements_from_postgres())
real_issues = export_real_operational_training_df(df)

synth_count = int((df["data_provenance"] == PROVENANCE_SYNTHETIC).sum()) if not df.empty else 0
manual_count = int((df["data_provenance"] == PROVENANCE_MANUAL_TEST).sum()) if not df.empty else 0
real_count = int((df["data_provenance"] == PROVENANCE_REAL).sum()) if not df.empty else 0

print(f"Total movements in PostgreSQL:            {len(df)}")
print(f"SYNTHETIC_DEMO movements:                 {synth_count}")
print(f"MANUAL_TEST movements:                    {manual_count}")
print(f"REAL_OPERATIONAL movements (all types):   {real_count}")
print(f"REAL_OPERATIONAL PRODUCTION_ISSUE rows:   {len(real_issues)}")

# Refresh derived CSV exports directly from PostgreSQL (never used as source of truth)
export_movements_csv_from_postgres(os.path.join(BASE_DIR, "all_movements.csv"), real_production_issues_only=False)
export_movements_csv_from_postgres(
    os.path.join(BASE_DIR, "real_operational_movements.csv"), real_production_issues_only=True
)

if not real_issues.empty:
    daily_real = aggregate_production_issue_daily_demand(real_issues)
    summary = (
        daily_real.groupby("sku", as_index=False)
        .agg(
            real_daily_demand_rows=("demand_date", "count"),
            first_real_date=("demand_date", "min"),
            last_real_date=("demand_date", "max"),
            total_real_issue_events=("issue_event_count", "sum"),
            total_real_units=("daily_demand", "sum"),
        )
        .sort_values("real_daily_demand_rows", ascending=False)
    )
    print("\n--- Real Operational PRODUCTION_ISSUE Summary by SKU ---")
    print(summary.to_string(index=False))
else:
    print("\nNo REAL_OPERATIONAL PRODUCTION_ISSUE rows found yet.")
