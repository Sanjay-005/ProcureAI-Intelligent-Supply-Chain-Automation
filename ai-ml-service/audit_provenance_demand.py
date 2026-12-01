from __future__ import annotations

import argparse
import os
import pandas as pd

from app.ledger_db import load_movements_from_postgres
from app.movement_provenance import (
    attach_movement_provenance,
    build_provenance_issue_audit,
    export_real_operational_training_df,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit PRODUCTION_ISSUE movements by provenance.")
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="Optional offline CSV path. When omitted, reads live from PostgreSQL.",
    )
    parser.add_argument("--sku", type=str, default=None, help="Optional SKU filter for real export.")
    parser.add_argument(
        "--export-all-csv",
        type=str,
        default=None,
        help="Optional derived CSV snapshot path for all DB rows.",
    )
    parser.add_argument(
        "--export-real-csv",
        type=str,
        default=None,
        help="Optional output CSV path containing ONLY REAL_OPERATIONAL PRODUCTION_ISSUE rows.",
    )
    args = parser.parse_args()

    if args.csv:
        df = pd.read_csv(args.csv)
    else:
        df = load_movements_from_postgres(sku=args.sku)

    tagged = attach_movement_provenance(df)
    audit_df = build_provenance_issue_audit(tagged)

    print("=== Total Ledger Rows by Provenance ===")
    if tagged.empty:
        print("(no rows)")
    else:
        print(tagged["data_provenance"].value_counts().to_string())

    print("\n=== PRODUCTION_ISSUE Breakdown by Provenance & SKU ===")
    print(audit_df.to_string(index=False))

    real_only = export_real_operational_training_df(tagged, sku=args.sku)
    print(f"\nREAL_OPERATIONAL PRODUCTION_ISSUE rows available for export: {len(real_only)}")

    if args.export_all_csv:
        out_dir = os.path.dirname(os.path.abspath(args.export_all_csv))
        os.makedirs(out_dir, exist_ok=True)
        tagged.to_csv(args.export_all_csv, index=False)
        print(f"[EXPORTED] Derived ledger snapshot written -> {args.export_all_csv}")

    if args.export_real_csv:
        out_dir = os.path.dirname(os.path.abspath(args.export_real_csv))
        os.makedirs(out_dir, exist_ok=True)
        real_only.to_csv(args.export_real_csv, index=False)
        print(f"[EXPORTED] REAL_OPERATIONAL PRODUCTION_ISSUE rows written -> {args.export_real_csv}")


if __name__ == "__main__":
    main()