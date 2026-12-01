from __future__ import annotations

import pandas as pd

from app.demand_history import build_sku_demand_history
from app.movement_provenance import (
    PROVENANCE_MANUAL_TEST,
    PROVENANCE_REAL,
    PROVENANCE_SYNTHETIC,
    attach_movement_provenance,
    build_provenance_issue_audit,
    classify_movement_provenance,
    export_real_operational_training_df,
)


def test_never_infers_real_from_missing_synthetic_marker():
    assert (
        classify_movement_provenance(
            reason="Muda, Muda...",
            reference_code="WO-104",
        )
        == PROVENANCE_MANUAL_TEST
    )
    assert (
        classify_movement_provenance(
            reason="Testing Battery issue",
            reference_code="WO-104",
        )
        == PROVENANCE_MANUAL_TEST
    )
    assert (
        classify_movement_provenance(
            reason=None,
            reference_code=None,
        )
        == PROVENANCE_MANUAL_TEST
    )


def test_explicit_provenance_and_markers():
    assert (
        classify_movement_provenance(
            reason="[SYNTHETIC_DEMO] Daily issue",
            reference_code="SYN-WO-001",
        )
        == PROVENANCE_SYNTHETIC
    )
    assert (
        classify_movement_provenance(
            reason="Line 1 batch consumption",
            reference_code="PROD-WO-2026-010",
        )
        == PROVENANCE_REAL
    )
    assert (
        classify_movement_provenance(
            reason="Unlabeled row",
            reference_code="CUSTOM-1",
            explicit_provenance="REAL_OPERATIONAL",
        )
        == PROVENANCE_REAL
    )


def test_audit_and_real_export_exclude_synthetic_and_manual_test():
    df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "SYN-WO-1",
                "reason": "[SYNTHETIC_DEMO] seed",
                "created_at": "2026-11-20 10:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -200,
                "reference_code": "WO-104",
                "reason": "Testing Battery issue",
                "created_at": "2026-11-28 21:06:20",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -15,
                "reference_code": "PROD-WO-2026-001",
                "reason": "Assembly line issue",
                "created_at": "2026-11-29 09:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PURCHASE_RECEIPT",
                "quantity_delta": 100,
                "reference_code": "PROD-PO-2026-001",
                "reason": "Supplier delivery",
                "created_at": "2026-11-29 11:00:00",
            },
        ]
    )

    tagged = attach_movement_provenance(df)
    audit = build_provenance_issue_audit(tagged)

    real_row = audit[
        (audit["data_provenance"] == PROVENANCE_REAL) & (audit["sku"] == "BAT-LI-65WH")
    ].iloc[0]
    assert real_row["issue_movement_count"] == 1
    assert real_row["daily_demand_rows"] == 1
    assert real_row["first_issue_date"] == "2026-11-29"
    assert real_row["last_issue_date"] == "2026-11-29"
    assert real_row["total_issue_units"] == 15.0

    synth_row = audit[
        (audit["data_provenance"] == PROVENANCE_SYNTHETIC) & (audit["sku"] == "BAT-LI-65WH")
    ].iloc[0]
    assert synth_row["issue_movement_count"] == 1
    assert synth_row["total_issue_units"] == 20.0

    manual_row = audit[
        (audit["data_provenance"] == PROVENANCE_MANUAL_TEST) & (audit["sku"] == "BAT-LI-65WH")
    ].iloc[0]
    assert manual_row["issue_movement_count"] == 1
    assert manual_row["total_issue_units"] == 200.0

    real_export = export_real_operational_training_df(tagged, sku="BAT-LI-65WH")
    assert len(real_export) == 1
    assert real_export.iloc[0]["reference_code"] == "PROD-WO-2026-001"


def test_demand_history_keeps_provenances_separate_and_ignores_non_issue_movements():
    df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "SYN-WO-1",
                "reason": "[SYNTHETIC_DEMO] seed",
                "created_at": "2026-11-20 10:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -200,
                "reference_code": "WO-104",
                "reason": "Manual ledger entry (PRODUCTION_ISSUE)",
                "created_at": "2026-11-28 21:06:20",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "SUPPLIER_RECEIPT",
                "quantity_delta": 150,
                "reference_code": "PO-2026-0001",
                "reason": "Receipt should not count as demand",
                "created_at": "2026-11-29 09:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "CYCLE_ADJUSTMENT",
                "quantity_delta": -10,
                "reference_code": "PROD-WO-2026-009",
                "reason": "Cycle count correction",
                "created_at": "2026-11-29 10:00:00",
            },
        ]
    )

    history = build_sku_demand_history(df, sku="BAT-LI-65WH")
    assert history["has_real_operational_history"] is False
    assert history["daily_row_counts"] == {
        "REAL_OPERATIONAL": 0,
        "SYNTHETIC_DEMO": 1,
        "MANUAL_TEST": 1,
    }
    assert history["series"]["REAL_OPERATIONAL"] == []
    assert len(history["series"]["SYNTHETIC_DEMO"]) == 1
    assert len(history["series"]["MANUAL_TEST"]) == 1
    assert "No real operational history yet" in history["notices"]


def test_event_date_aggregation_uses_movement_date_and_real_export_excludes_non_issues():
    df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -14,
                "reference_code": "PROD-WO-2026-011",
                "reason": "Entered late for yesterday shift",
                "data_provenance": "REAL_OPERATIONAL",
                "movement_date": "2026-11-28",
                "created_at": "2026-11-30 09:15:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "SUPPLIER_RECEIPT",
                "quantity_delta": 100,
                "reference_code": "PO-2026-0001",
                "reason": "Supplier delivery",
                "data_provenance": "REAL_OPERATIONAL",
                "movement_date": "2026-11-28",
                "created_at": "2026-11-28 14:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "SYN-WO-55",
                "reason": "[SYNTHETIC_DEMO] seed",
                "data_provenance": "SYNTHETIC_DEMO",
                "movement_date": "2026-11-28",
                "created_at": "2026-11-29 10:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -50,
                "reference_code": "WO-104",
                "reason": "Manual QA",
                "data_provenance": "MANUAL_TEST",
                "movement_date": "2026-11-28",
                "created_at": "2026-11-29 11:00:00",
            },
        ]
    )

    history = build_sku_demand_history(df, sku="BAT-LI-65WH")
    assert history["has_real_operational_history"] is True
    assert history["series"]["REAL_OPERATIONAL"] == [
        {
            "demand_date": "2026-11-28",
            "daily_demand": 14.0,
            "issue_event_count": 1,
            "data_provenance": "REAL_OPERATIONAL",
        }
    ]
    assert history["series"]["SYNTHETIC_DEMO"][0]["demand_date"] == "2026-11-28"
    assert history["series"]["MANUAL_TEST"][0]["demand_date"] == "2026-11-28"

    real_export = export_real_operational_training_df(df, sku="BAT-LI-65WH")
    assert len(real_export) == 1
    assert real_export.iloc[0]["movement_type"] == "PRODUCTION_ISSUE"
    assert real_export.iloc[0]["data_provenance"] == "REAL_OPERATIONAL"
    assert real_export.iloc[0]["reference_code"] == "PROD-WO-2026-011"


def test_demand_history_endpoint_reads_from_live_postgres_loader(monkeypatch):
    from fastapi import HTTPException
    from app import main as app_main

    sample_df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -12,
                "reference_code": "PROD-WO-2026-101",
                "reason": "Shift A",
                "data_provenance": "REAL_OPERATIONAL",
                "movement_date": "2026-11-29",
                "created_at": "2026-11-30 08:00:00",
            }
        ]
    )

    monkeypatch.setattr(app_main, "load_movements_from_postgres", lambda sku: sample_df)
    payload = app_main.get_sku_demand_history_endpoint("BAT-LI-65WH")
    assert payload["has_real_operational_history"] is True
    assert payload["series"]["REAL_OPERATIONAL"][0]["demand_date"] == "2026-11-29"
    assert payload["series"]["REAL_OPERATIONAL"][0]["daily_demand"] == 12.0

    def _raise_db_error(sku):
        raise RuntimeError("DB offline")

    monkeypatch.setattr(app_main, "load_movements_from_postgres", _raise_db_error)
    try:
        app_main.get_sku_demand_history_endpoint("BAT-LI-65WH")
        assert False, "Expected HTTPException 503 when PostgreSQL is unreachable"
    except HTTPException as exc:
        assert exc.status_code == 503


def test_training_is_gated_when_no_real_operational_issue_rows_exist(tmp_path):
    import pytest
    from train_sku_demand_model import train_and_evaluate_sku_model

    non_real_df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "SYN-WO-1",
                "reason": "[SYNTHETIC_DEMO] seed",
                "data_provenance": "SYNTHETIC_DEMO",
                "movement_date": "2026-11-20",
                "created_at": "2026-11-20 10:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "WO-104",
                "reason": "Manual QA",
                "data_provenance": "MANUAL_TEST",
                "movement_date": "2026-11-21",
                "created_at": "2026-11-21 10:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "SUPPLIER_RECEIPT",
                "quantity_delta": 100,
                "reference_code": "PO-2026-0001",
                "reason": "Receipt is not demand",
                "data_provenance": "REAL_OPERATIONAL",
                "movement_date": "2026-11-22",
                "created_at": "2026-11-22 10:00:00",
            },
        ]
    )

    with pytest.raises(ValueError, match="No REAL_OPERATIONAL PRODUCTION_ISSUE"):
        train_and_evaluate_sku_model(
            movements_df=non_real_df,
            sku_filter="BAT-LI-65WH",
            model_output_path=str(tmp_path / "should_not_exist.joblib"),
        )
    assert not (tmp_path / "should_not_exist.joblib").exists()


def test_demand_history_separates_direct_and_derived_bom_and_excludes_bom_from_real_export():
    df = pd.DataFrame(
        [
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -6,
                "reference_code": "DEMO-WO-001",
                "reason": "[SYNTHETIC_DEMO] BOM expansion DEMO-WO-001 (3 x LAPTOP-WORKSTATION-2BAT @ 2/unit)",
                "data_provenance": "SYNTHETIC_DEMO",
                "demand_source": "DERIVED_BOM_DEMAND",
                "movement_date": "2026-12-01",
                "created_at": "2026-12-01 18:00:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -20,
                "reference_code": "WO-104",
                "reason": "Manual QA",
                "data_provenance": "MANUAL_TEST",
                "demand_source": "DIRECT_PRODUCTION_ISSUE",
                "movement_date": "2026-12-01",
                "created_at": "2026-12-01 16:12:00",
            },
            {
                "sku": "BAT-LI-65WH",
                "movement_type": "PRODUCTION_ISSUE",
                "quantity_delta": -10,
                "reference_code": "DEMO-BOM-REAL-ATTEMPT",
                "reason": "Even if mislabeled, DERIVED_BOM_DEMAND stays out of real export",
                "data_provenance": "REAL_OPERATIONAL",
                "demand_source": "DERIVED_BOM_DEMAND",
                "movement_date": "2026-12-01",
                "created_at": "2026-12-01 18:10:00",
            },
        ]
    )

    history = build_sku_demand_history(df, sku="BAT-LI-65WH")
    assert history["has_real_operational_history"] is False
    assert history["daily_row_counts"] == {
        "REAL_OPERATIONAL": 0,
        "SYNTHETIC_DEMO": 1,
        "MANUAL_TEST": 1,
    }
    assert history["demand_source_counts"] == {
        "DIRECT_PRODUCTION_ISSUE": 1,
        "DERIVED_BOM_DEMAND": 1,
    }
    assert len(history["demand_source_series"]["DIRECT_PRODUCTION_ISSUE"]) == 1
    assert len(history["demand_source_series"]["DERIVED_BOM_DEMAND"]) == 1
    assert history["demand_source_series"]["DERIVED_BOM_DEMAND"][0]["daily_demand"] == 16.0
    assert history["demand_source_series"]["DERIVED_BOM_DEMAND"][0]["issue_event_count"] == 2

    real_export = export_real_operational_training_df(df, sku="BAT-LI-65WH")
    assert len(real_export) == 0


def test_live_reorder_planning_does_not_load_sku_demand_forecaster_artifact(monkeypatch):
    from app import services

    assert "sku_demand_forecaster" not in services.DEMAND_MODEL_PATH
    assert not hasattr(services, "sku_demand_artifact")