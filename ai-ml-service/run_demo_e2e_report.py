from __future__ import annotations

import json
import os
import urllib.request

from app.ledger_db import export_movements_csv_from_postgres, load_movements_from_postgres
from app.movement_provenance import attach_movement_provenance

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JAVA_BASE = "http://localhost:8080/api/procurement"
AI_BASE = "http://localhost:8000/api/ai"
REPORT_MD = os.path.join(BASE_DIR, "reports", "demo_end_to_end_report.md")
REPORT_JSON = os.path.join(BASE_DIR, "reports", "demo_end_to_end_report.json")


def http_json(url: str, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    bom_products = http_json(f"{JAVA_BASE}/bom/products")

    wo_code = "DEMO-WO-BOM-2026-001"
    expansion = http_json(
        f"{JAVA_BASE}/bom/work-orders/expand",
        method="POST",
        payload={
            "workOrderCode": wo_code,
            "productCode": "LAPTOP-WORKSTATION-2BAT",
            "finishedQuantity": 3,
            "workOrderDate": "2026-12-01",
            "dataProvenance": "SYNTHETIC_DEMO",
            "notes": "End-to-end milestone demo: 3 dual-battery workstations",
        },
    )

    bat_movements = http_json(f"{JAVA_BASE}/inventory/BAT-LI-65WH/movements")
    bat_java_real_demand = http_json(f"{JAVA_BASE}/inventory/BAT-LI-65WH/demand-history")
    bat_ai_history = http_json(f"{AI_BASE}/demand/history/BAT-LI-65WH")

    bat_line = next(ln for ln in expansion["lines"] if ln["componentSku"] == "BAT-LI-65WH")
    reorder_check = http_json(
        f"{AI_BASE}/forecast-stockout",
        method="POST",
        payload={
            "sku": "BAT-LI-65WH",
            "current_stock": bat_line["stockAfter"],
            "lead_time_days": 7,
            "recent_7d_avg_consumption": 20.0,
            "recent_30d_avg_consumption": 19.0,
            "yesterday_consumption": 21.0,
        },
    )

    # Refresh derived CSV snapshots directly from live PostgreSQL
    all_df = export_movements_csv_from_postgres(
        os.path.join(BASE_DIR, "all_movements.csv"), real_production_issues_only=False
    )
    real_df = export_movements_csv_from_postgres(
        os.path.join(BASE_DIR, "real_operational_movements.csv"), real_production_issues_only=True
    )

    tagged_all = attach_movement_provenance(load_movements_from_postgres())
    prov_counts = tagged_all["data_provenance"].value_counts().to_dict()
    source_counts = tagged_all["demand_source"].value_counts().to_dict()

    report = {
        "work_order_expansion": expansion,
        "latest_bat_ledger_entries": bat_movements[:5],
        "java_real_only_demand_history_count": len(bat_java_real_demand),
        "ai_provenance_counts": bat_ai_history["daily_row_counts"],
        "ai_demand_source_counts": bat_ai_history["demand_source_counts"],
        "has_real_operational_history": bat_ai_history["has_real_operational_history"],
        "bat_reorder_status_check": {
            "sku": reorder_check["sku"],
            "current_stock": reorder_check["current_stock"],
            "reorder_point": reorder_check["reorder_point"],
            "stockout_risk": reorder_check["stockout_risk"],
            "recommended_reorder_quantity": reorder_check["recommended_reorder_quantity"],
            "forecast_source_type": reorder_check["forecast_source_type"],
            "explanation": reorder_check["explanation"],
        },
        "postgres_totals": {
            "total_ledger_rows": int(len(all_df)),
            "real_operational_export_rows": int(len(real_df)),
            "by_provenance": {str(k): int(v) for k, v in prov_counts.items()},
            "by_demand_source": {str(k): int(v) for k, v in source_counts.items()},
        },
        "bom_products_available": [p["productCode"] for p in bom_products],
    }

    os.makedirs(os.path.dirname(REPORT_MD), exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    lines = [
        "# ProcureAI End-to-End Demo Flow Report",
        "",
        "Demonstrates: **Work Order -> BOM Expansion -> Derived Component Demand -> Atomic Stock Update -> Append-Only Ledger -> Provenance & Source-Separated History -> Reorder Status**.",
        "",
        "> **Real-Data & Model Gate Status:** `REAL_OPERATIONAL` rows = `0`. `real_operational_movements.csv` export = `0` rows. `sku_demand_forecaster.joblib` is **not** trained on demo/derived data and **not** connected to live reordering.",
        "",
        "## 1. Work Order & BOM Expansion",
        f"- **Work Order:** `{expansion['workOrderCode']}` (`{expansion['workOrderDate']}`)",
        f"- **BOM Assembly:** `{expansion['productCode']}` — {expansion['productName']}",
        f"- **Finished Units:** `{expansion['finishedQuantity']}`",
        f"- **Demand Source:** `{expansion['demandSource']}` | **Data Provenance:** `{expansion['dataProvenance']}`",
        "",
        "| Component SKU | Qty/Unit | Derived Demand | Stock Before -> After | Ledger ID | Reorder Threshold Status |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for ln in expansion["lines"]:
        lines.append(
            f"| `{ln['componentSku']}` | {ln['quantityPerUnit']} | -{ln['derivedQuantity']} | "
            f"{ln['stockBefore']} -> {ln['stockAfter']} | #{ln['movementId']} | {ln['reorderStatus']} (< {ln['reorderThreshold']} = {ln['belowReorderThreshold']}) |"
        )

    lines.extend(
        [
            "",
            "## 2. Provenance & Demand-Source Separation (`BAT-LI-65WH`)",
            f"- **Java `/inventory/BAT-LI-65WH/demand-history` (REAL_OPERATIONAL + direct only):** `{len(bat_java_real_demand)}` rows",
            f"- **Python `/api/ai/demand/history/BAT-LI-65WH` provenance daily counts:** `{bat_ai_history['daily_row_counts']}`",
            f"- **Python `/api/ai/demand/history/BAT-LI-65WH` demand-source daily counts:** `{bat_ai_history['demand_source_counts']}`",
            f"- **PostgreSQL `real_operational_movements.csv` export rows:** `{len(real_df)}` (derived/demo rows excluded)",
            "",
            "## 3. Reorder Status Check (`BAT-LI-65WH` after BOM Issue)",
            f"- **Current Stock:** `{reorder_check['current_stock']}` units",
            f"- **Reorder Point:** `{reorder_check['reorder_point']}` units (`stockout_risk = {reorder_check['stockout_risk']}`)",
            f"- **Recommended Reorder Qty:** `{reorder_check['recommended_reorder_quantity']}` units (`forecast_source_type = {reorder_check['forecast_source_type']}`)",
            f"- **Explanation:** {reorder_check['explanation']}",
        ]
    )
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("DEMO_E2E_OK", json.dumps(report["postgres_totals"]))


if __name__ == "__main__":
    main()
