from __future__ import annotations

from typing import Any
import pandas as pd

from app.movement_provenance import (
    DEMAND_SOURCE_DERIVED_BOM,
    DEMAND_SOURCE_DIRECT,
    PROVENANCE_MANUAL_TEST,
    PROVENANCE_REAL,
    PROVENANCE_SYNTHETIC,
    VALID_PROVENANCES,
    attach_movement_provenance,
)
from app.sku_demand_features import aggregate_production_issue_daily_demand


def _to_daily_points(rows_df: pd.DataFrame, label_key: str, label_val: str) -> list[dict[str, Any]]:
    daily = aggregate_production_issue_daily_demand(rows_df)
    points: list[dict[str, Any]] = []
    if not daily.empty:
        for _, row in daily.sort_values("demand_date").iterrows():
            points.append(
                {
                    "demand_date": str(pd.Timestamp(row["demand_date"]).date()),
                    "daily_demand": float(row["daily_demand"]),
                    "issue_event_count": int(row["issue_event_count"]),
                    label_key: label_val,
                }
            )
    return points


def build_sku_demand_history(movements_df: pd.DataFrame, sku: str) -> dict[str, Any]:
    """
    Returns historical daily PRODUCTION_ISSUE usage for a single SKU split strictly by:
    - provenance: REAL_OPERATIONAL (direct only), SYNTHETIC_DEMO, MANUAL_TEST
    - demand source: DIRECT_PRODUCTION_ISSUE vs DERIVED_BOM_DEMAND
    Never mixes derived/demo/manual sources into REAL_OPERATIONAL or triggers training/reordering.
    """
    target_sku = str(sku).strip()
    tagged = attach_movement_provenance(movements_df)
    sku_rows = tagged[tagged["sku"].astype(str).str.strip() == target_sku].copy()

    series_by_provenance: dict[str, list[dict[str, Any]]] = {}
    counts_by_provenance: dict[str, int] = {}

    for prov in VALID_PROVENANCES:
        prov_rows = sku_rows[sku_rows["data_provenance"] == prov]
        if prov == PROVENANCE_REAL:
            prov_rows = prov_rows[prov_rows["demand_source"] == DEMAND_SOURCE_DIRECT]
        points = _to_daily_points(prov_rows, "data_provenance", prov)
        counts_by_provenance[prov] = int(len(points))
        series_by_provenance[prov] = points

    demand_source_series: dict[str, list[dict[str, Any]]] = {}
    demand_source_counts: dict[str, int] = {}
    for src in (DEMAND_SOURCE_DIRECT, DEMAND_SOURCE_DERIVED_BOM):
        src_rows = sku_rows[sku_rows["demand_source"] == src]
        points = _to_daily_points(src_rows, "demand_source", src)
        demand_source_counts[src] = int(len(points))
        demand_source_series[src] = points

    real_count = counts_by_provenance[PROVENANCE_REAL]
    notices: list[str] = []
    if real_count == 0:
        notices.append("No real operational history yet")
    if counts_by_provenance[PROVENANCE_SYNTHETIC] > 0:
        notices.append(
            "Synthetic demo rows are shown for chart and pipeline testing only, not real factory demand."
        )
    if counts_by_provenance[PROVENANCE_MANUAL_TEST] > 0:
        notices.append(
            "Manual test rows are shown for audit visibility only and do not represent normal operational usage."
        )
    if demand_source_counts[DEMAND_SOURCE_DERIVED_BOM] > 0:
        notices.append(
            "Derived BOM demand rows come from demo work-order expansion and are kept separate from direct issues and real operational exports."
        )

    return {
        "sku": target_sku,
        "view_type": "historical_usage",
        "series": {
            PROVENANCE_REAL: series_by_provenance[PROVENANCE_REAL],
            PROVENANCE_SYNTHETIC: series_by_provenance[PROVENANCE_SYNTHETIC],
            PROVENANCE_MANUAL_TEST: series_by_provenance[PROVENANCE_MANUAL_TEST],
        },
        "demand_source_series": {
            DEMAND_SOURCE_DIRECT: demand_source_series[DEMAND_SOURCE_DIRECT],
            DEMAND_SOURCE_DERIVED_BOM: demand_source_series[DEMAND_SOURCE_DERIVED_BOM],
        },
        "daily_row_counts": counts_by_provenance,
        "demand_source_counts": demand_source_counts,
        "has_real_operational_history": real_count > 0,
        "notices": notices,
    }
