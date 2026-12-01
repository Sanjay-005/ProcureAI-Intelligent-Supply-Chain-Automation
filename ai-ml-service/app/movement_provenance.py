from __future__ import annotations

import re
from typing import Optional
import pandas as pd

from app.sku_demand_features import SYNTHETIC_MARKERS, aggregate_production_issue_daily_demand

PROVENANCE_REAL = "REAL_OPERATIONAL"
PROVENANCE_SYNTHETIC = "SYNTHETIC_DEMO"
PROVENANCE_MANUAL_TEST = "MANUAL_TEST"
VALID_PROVENANCES = (PROVENANCE_REAL, PROVENANCE_SYNTHETIC, PROVENANCE_MANUAL_TEST)

DEMAND_SOURCE_DIRECT = "DIRECT_PRODUCTION_ISSUE"
DEMAND_SOURCE_DERIVED_BOM = "DERIVED_BOM_DEMAND"
DEMAND_SOURCE_NON_DEMAND = "NON_DEMAND_MOVEMENT"

MANUAL_TEST_REF_EXACT = {"WO-104"}
MANUAL_TEST_PHRASES = (
    "JUST FOR FUN",
    "MUDA, MUDA",
    "TESTING ",
    "SMOKE TEST",
    "STRESS TEST",
    "MANUAL TEST",
)
# Conservative operational reference pattern (e.g., PROD-WO-2026-001) when explicitly structured
OPERATIONAL_REF_PATTERN = re.compile(r"^(PROD|OP|MFG)-WO-\d+", re.IGNORECASE)


def classify_movement_provenance(
    reason: Optional[str],
    reference_code: Optional[str],
    explicit_provenance: Optional[str] = None,
) -> str:
    """
    Classifies a ledger movement into REAL_OPERATIONAL, SYNTHETIC_DEMO, or MANUAL_TEST.
    Never infers REAL_OPERATIONAL merely because a synthetic marker is missing.
    """
    if explicit_provenance:
        norm_prov = str(explicit_provenance).strip().upper()
        if norm_prov in VALID_PROVENANCES:
            return norm_prov

    ref_clean = (reference_code or "").strip().upper()
    reason_clean = (reason or "").strip().upper()
    combined = f"{reason_clean} {ref_clean}".strip()

    if any(marker in combined for marker in SYNTHETIC_MARKERS):
        return PROVENANCE_SYNTHETIC

    if ref_clean in MANUAL_TEST_REF_EXACT or any(phrase in combined for phrase in MANUAL_TEST_PHRASES):
        return PROVENANCE_MANUAL_TEST

    if OPERATIONAL_REF_PATTERN.match(ref_clean):
        return PROVENANCE_REAL

    # Unlabeled or ambiguous entries are treated as MANUAL_TEST rather than silently assuming real data
    return PROVENANCE_MANUAL_TEST


def classify_demand_source(
    movement_type: Optional[str],
    reason: Optional[str] = None,
    explicit_demand_source: Optional[str] = None,
) -> str:
    m_type = (movement_type or "").strip().upper()
    if m_type != "PRODUCTION_ISSUE":
        return DEMAND_SOURCE_NON_DEMAND
    if explicit_demand_source is not None and str(explicit_demand_source).strip() != "" and str(explicit_demand_source).lower() != "nan":
        norm = str(explicit_demand_source).strip().upper()
        if norm in (DEMAND_SOURCE_DIRECT, DEMAND_SOURCE_DERIVED_BOM):
            return norm
    reason_upper = (reason or "").strip().upper()
    if "BOM EXPANSION" in reason_upper or "DERIVED_BOM_DEMAND" in reason_upper:
        return DEMAND_SOURCE_DERIVED_BOM
    return DEMAND_SOURCE_DIRECT


def attach_movement_provenance(movements_df: pd.DataFrame) -> pd.DataFrame:
    """Returns a copy of movements_df with normalized `data_provenance` and `demand_source` columns."""
    df = movements_df.copy()
    reasons = df["reason"] if "reason" in df.columns else pd.Series([None] * len(df), index=df.index)
    refs = (
        df["reference_code"]
        if "reference_code" in df.columns
        else pd.Series([None] * len(df), index=df.index)
    )
    explicit = (
        df["data_provenance"]
        if "data_provenance" in df.columns
        else pd.Series([None] * len(df), index=df.index)
    )
    mtypes = (
        df["movement_type"]
        if "movement_type" in df.columns
        else pd.Series([None] * len(df), index=df.index)
    )
    explicit_src = (
        df["demand_source"]
        if "demand_source" in df.columns
        else pd.Series([None] * len(df), index=df.index)
    )
    df["data_provenance"] = [
        classify_movement_provenance(r, ref, prov)
        for r, ref, prov in zip(reasons, refs, explicit)
    ]
    df["demand_source"] = [
        classify_demand_source(mt, r, src)
        for mt, r, src in zip(mtypes, reasons, explicit_src)
    ]
    return df


def build_provenance_issue_audit(movements_df: pd.DataFrame) -> pd.DataFrame:
    """
    Reports PRODUCTION_ISSUE movement counts, daily-demand date counts, min/max dates,
    and total units separately for each provenance (REAL_OPERATIONAL, SYNTHETIC_DEMO, MANUAL_TEST).
    """
    prov_df = attach_movement_provenance(movements_df)
    rows: list[dict] = []

    if prov_df.empty:
        for prov in VALID_PROVENANCES:
            rows.append(
                {
                    "data_provenance": prov,
                    "sku": None,
                    "issue_movement_count": 0,
                    "daily_demand_rows": 0,
                    "first_issue_date": None,
                    "last_issue_date": None,
                    "total_issue_units": 0.0,
                }
            )
        return pd.DataFrame(rows)

    prov_df["movement_type_norm"] = prov_df["movement_type"].astype(str).str.strip().str.upper()
    issues_only = prov_df[prov_df["movement_type_norm"] == "PRODUCTION_ISSUE"].copy()

    for prov in VALID_PROVENANCES:
        sub = issues_only[issues_only["data_provenance"] == prov]
        if sub.empty:
            rows.append(
                {
                    "data_provenance": prov,
                    "sku": "(none)",
                    "issue_movement_count": 0,
                    "daily_demand_rows": 0,
                    "first_issue_date": None,
                    "last_issue_date": None,
                    "total_issue_units": 0.0,
                }
            )
            continue

        daily = aggregate_production_issue_daily_demand(sub)
        for sku, grp in daily.groupby("sku", sort=True):
            raw_sku_issues = sub[sub["sku"].astype(str).str.strip() == sku]
            rows.append(
                {
                    "data_provenance": prov,
                    "sku": sku,
                    "issue_movement_count": int(len(raw_sku_issues)),
                    "daily_demand_rows": int(len(grp)),
                    "first_issue_date": str(pd.Timestamp(grp["demand_date"].min()).date()),
                    "last_issue_date": str(pd.Timestamp(grp["demand_date"].max()).date()),
                    "total_issue_units": float(grp["daily_demand"].sum()),
                }
            )

    return pd.DataFrame(rows)


def export_real_operational_training_df(
    movements_df: pd.DataFrame,
    sku: Optional[str] = None,
) -> pd.DataFrame:
    """
    Filters ledger movements strictly to REAL_OPERATIONAL DIRECT_PRODUCTION_ISSUE rows
    (and optionally a single SKU) for future real-data training exports.
    Never includes SYNTHETIC_DEMO, MANUAL_TEST, DERIVED_BOM_DEMAND, or non-issue rows.
    """
    prov_df = attach_movement_provenance(movements_df)
    if prov_df.empty:
        return prov_df.reset_index(drop=True)
    prov_df["movement_type_norm"] = prov_df["movement_type"].astype(str).str.strip().str.upper()
    real_df = prov_df[
        (prov_df["data_provenance"] == PROVENANCE_REAL)
        & (prov_df["movement_type_norm"] == "PRODUCTION_ISSUE")
        & (prov_df["demand_source"] == DEMAND_SOURCE_DIRECT)
    ].drop(columns=["movement_type_norm"]).copy()
    if sku:
        real_df = real_df[real_df["sku"].astype(str).str.strip() == sku.strip()].copy()
    return real_df.reset_index(drop=True)