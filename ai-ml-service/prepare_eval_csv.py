import pandas as pd

SRC_CSV = "bat_movements.csv"
OUT_CSV = "bat_eval_clean.csv"

df = pd.read_csv(SRC_CSV)

# Identify manual/stress-test rows (such as WO-104 or rows without synthetic seed markers)
reason_str = df["reason"].fillna("").astype(str)
ref_str = df["reference_code"].fillna("").astype(str)

is_synthetic_seed = (
    reason_str.str.contains("[SYNTHETIC_DEMO]", regex=False)
    | ref_str.str.startswith("SYN-WO-")
)
is_manual_stress_test = ref_str.str.strip().eq("WO-104") | (~is_synthetic_seed)

excluded_df = df[is_manual_stress_test].copy()
clean_df = df[is_synthetic_seed].copy().sort_values(["created_at"]).reset_index(drop=True)

print(f"Total rows in {SRC_CSV}: {len(df)}")
print(f"Excluded manual/test rows:   {len(excluded_df)}")
if not excluded_df.empty:
    print(excluded_df[["sku", "movement_type", "quantity_delta", "stock_after", "reference_code", "reason", "created_at"]].to_string(index=False))

print(f"\nRetained synthetic rows in {OUT_CSV}: {len(clean_df)}")

# Check whether stock_after progresses chronologically across rows
if "stock_after" in clean_df.columns and len(clean_df) > 1:
    stock_diffs = clean_df["stock_after"].diff().dropna()
    non_monotonic_or_static = (stock_diffs == 0).all()
    print("\n--- stock_after Order Check ---")
    print("First 5 stock_after values:", clean_df["stock_after"].head(5).tolist())
    print("Last  5 stock_after values:", clean_df["stock_after"].tail(5).tolist())
    if non_monotonic_or_static:
        print(
            "[NOTE] stock_after is constant/flat across the seeded rows because the seed SQL copied "
            "i.current_stock (105) rather than computing a running balance per row. "
            "This does NOT affect daily demand aggregation (SUM(ABS(quantity_delta))), "
            "but if you display ledger stock history in a demo, compute running stock chronologically."
        )
    else:
        print("[OK] stock_after changes across chronological rows.")

clean_df.to_csv(OUT_CSV, index=False)
print(f"\n[SAVED] Reproducible evaluation dataset written -> {OUT_CSV}")
