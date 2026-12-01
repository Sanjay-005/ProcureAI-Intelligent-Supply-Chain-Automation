# ProcureAI End-to-End Demo Flow Report

Demonstrates: **Work Order -> BOM Expansion -> Derived Component Demand -> Atomic Stock Update -> Append-Only Ledger -> Provenance & Source-Separated History -> Reorder Status**.

> **Real-Data & Model Gate Status:** `REAL_OPERATIONAL` rows = `0`. `real_operational_movements.csv` export = `0` rows. `sku_demand_forecaster.joblib` is **not** trained on demo/derived data and **not** connected to live reordering.

## 1. Work Order & BOM Expansion
- **Work Order:** `DEMO-WO-BOM-2026-001` (`2026-12-01`)
- **BOM Assembly:** `LAPTOP-WORKSTATION-2BAT` — ABC Mobile Workstation Dual-Battery Pack (Demo BOM)
- **Finished Units:** `3`
- **Demand Source:** `DERIVED_BOM_DEMAND` | **Data Provenance:** `SYNTHETIC_DEMO`

| Component SKU | Qty/Unit | Derived Demand | Stock Before -> After | Ledger ID | Reorder Threshold Status |
|---|---:|---:|---:|---:|---|
| `CPU-I7-13700H` | 1 | -3 | 549 -> 546 | #47 | OK (< 100 = False) |
| `BAT-LI-65WH` | 2 | -6 | 85 -> 79 | #48 | REORDER_BELOW_THRESHOLD (< 150 = True) |
| `SSD-NVME-1TB` | 2 | -6 | 547 -> 541 | #49 | OK (< 120 = False) |

## 2. Provenance & Demand-Source Separation (`BAT-LI-65WH`)
- **Java `/inventory/BAT-LI-65WH/demand-history` (REAL_OPERATIONAL + direct only):** `0` rows
- **Python `/api/ai/demand/history/BAT-LI-65WH` provenance daily counts:** `{'REAL_OPERATIONAL': 0, 'SYNTHETIC_DEMO': 36, 'MANUAL_TEST': 4}`
- **Python `/api/ai/demand/history/BAT-LI-65WH` demand-source daily counts:** `{'DIRECT_PRODUCTION_ISSUE': 37, 'DERIVED_BOM_DEMAND': 1}`
- **PostgreSQL `real_operational_movements.csv` export rows:** `0` (derived/demo rows excluded)

## 3. Reorder Status Check (`BAT-LI-65WH` after BOM Issue)
- **Current Stock:** `79` units
- **Reorder Point:** `233.3` units (`stockout_risk = True`)
- **Recommended Reorder Qty:** `411` units (`forecast_source_type = fallback_demo_estimate`)
- **Explanation:** REORDER RECOMMENDED [fallback/demo estimate (not a calibrated SKU-specific ML forecast)]: Current stock (79 units) is at or below the reorder point (233.3 units = 163.31 lead-time demand + 69.99 safety stock), lasting ~3.4 days at 23.33 units/day. Recommended order quantity is 411 units to reach target stock (489.93 units over 21 days). Human review/approval is required before issuing any PO.
