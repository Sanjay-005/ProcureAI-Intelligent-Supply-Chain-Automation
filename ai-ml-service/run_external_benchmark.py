from __future__ import annotations

import argparse
import hashlib
import json
import os

from app.external_benchmark import DEFAULT_SBA_ALPHA, load_dataco_csv, run_dataco_sku_benchmark

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATACO_CSV = os.path.join(BASE_DIR, "data", "DataCoSupplyChainDataset.csv")
DEFAULT_JSON_OUT = os.path.join(BASE_DIR, "reports", "external_dataco_sku_benchmark.json")
DEFAULT_MD_OUT = os.path.join(BASE_DIR, "reports", "external_dataco_sku_benchmark.md")


def _fmt_opt(val: float | None) -> str:
    return f"{val:.4f}" if val is not None else "N/A"


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _render_markdown_report(result: dict) -> str:
    assump = result["dataset_assumptions"]
    sba_cmp = result["sba_vs_rolling_30d"]
    uncertainty = sba_cmp["paired_uncertainty"]
    sha_line = f"`{result['dataset_sha256']}`" if result.get("dataset_sha256") else "`N/A`"
    lines = [
        "# External Public Dataset SKU Benchmark (Rolling-Origin + Croston SBA)",
        "",
        f"> **Experiment Type:** `{result['experiment_type']}`  ",
        f"> **Provenance:** `{result['provenance']}`  ",
        f"> **Target:** {result['target_description']}  ",
        f"> **Horizon:** {result['forecast_horizon']}  ",
        f"> **Is Real Factory History:** `{result['is_real_factory_history']}`  ",
        f"> **Connected to Live Reordering:** `{result['connected_to_live_reordering']}`  ",
        f"> **Notice:** {result['disclaimer']}",
        "",
        "## Dataset, Parameter, & Metric Assumptions",
        f"- **Dataset Source:** `{result['dataset_source']}` ({result['granularity']})",
        f"- **Dataset SHA-256:** {sha_line}",
        f"- **Evaluation Protocol:** `{result['evaluation_protocol']}` (`total_oof_rows={result['total_oof_rows']}`)",
        f"- **Croston SBA Parameter:** {result['sba_parameter_policy']}",
        f"- **Date Field Used:** {assump['date_field_used']}",
        f"- **Quantity Field Used:** {assump['quantity_field_used']} (raw negative/zero lines: `{assump['negative_or_zero_qty_lines_in_raw']}`, null lines: `{assump['null_qty_lines_in_raw']}`)",
        f"- **Returns & Cancellations:** {assump['returns_handling']} Excluded counts: `{assump['excluded_order_line_counts']}` (retained `{assump['retained_order_lines']}` / `{assump['raw_order_lines']}` raw order lines).",
        f"- **Absent `(item, date)` Handling:** {assump['absent_date_meaning_and_zero_fill']}",
        f"- **SKU Selection Scope:** {assump['selection_scope']}",
        f"- **Intermittent Metric Limitations:** {result['intermittent_metric_limitations']}",
        "",
        "## Croston SBA vs. 30-Day Moving Average Summary",
        f"- **Pooled MAE:** `Croston_SBA = {sba_cmp['sba_pooled_mae']:.4f}` vs. `Baseline_Rolling_30d = {sba_cmp['rolling_30d_pooled_mae']:.4f}` (`RelMAE = {_fmt_opt(sba_cmp['sba_pooled_rel_mae_vs_30d'])}`, `MASE vs 1d Naive = {_fmt_opt(sba_cmp['sba_pooled_mase_vs_naive_1d'])}`)",
        f"- **Pooled WAPE / Bias:** `WAPE = {sba_cmp['sba_pooled_wape_pct']:.2f}%`, `Bias (mean error) = {sba_cmp['sba_pooled_bias']:+.4f}`",
        f"- **Folds Won by Croston SBA vs. 30d Baseline:** `{sba_cmp['folds_sba_beats_30d_mae']} / {sba_cmp['total_folds']}`",
        f"- **SKUs Won by Croston SBA vs. 30d Baseline:** `{sba_cmp['skus_sba_beats_30d_mae']} / {sba_cmp['total_skus']}`",
        "",
        "## Paired SKU-Level Uncertainty (`Croston_SBA MAE - Baseline_Rolling_30d MAE`)",
        f"- **Method:** {uncertainty['overall']['method']}",
        f"- **Interpretation Rule:** {uncertainty['overall']['difference_definition']}",
        "",
        "| Scope | SKUs | OOF Rows | SBA / 30d Wins | Mean Paired MAE Diff (95% CI) | Median Paired Diff | Pooled OOF MAE Diff (95% CI) | CI Includes 0? |",
        "|---|---:|---:|---:|---|---:|---|:---:|",
    ]
    uncertainty_rows = [("All selected SKUs", uncertainty["overall"])] + [
        (f"`{reg_name}`", reg_u) for reg_name, reg_u in uncertainty["by_regime"].items()
    ]
    for scope_label, u in uncertainty_rows:
        includes_zero = "Yes" if (u["mean_ci95_includes_zero"] or u["pooled_ci95_includes_zero"]) else "No"
        lines.append(
            f"| {scope_label} | {u['sku_count']} | {u['total_oof_rows']} | "
            f"{u['sba_wins']} / {u['baseline_30d_wins']} | "
            f"{u['mean_paired_mae_diff']:+.4f} ([{u['mean_paired_mae_diff_ci95'][0]:+.4f}, {u['mean_paired_mae_diff_ci95'][1]:+.4f}]) | "
            f"{u['median_paired_mae_diff']:+.4f} | "
            f"{u['pooled_oof_mae_diff']:+.4f} ([{u['pooled_oof_mae_diff_ci95'][0]:+.4f}, {u['pooled_oof_mae_diff_ci95'][1]:+.4f}]) | "
            f"{includes_zero} |"
        )
    lines.append("")
    for scope_label, u in uncertainty_rows:
        lines.append(f"- **{scope_label} Uncertainty Note:** {u['verdict']}")
    lines.extend(
        [
            "",
            "## Pooled Out-of-Fold & Cross-Fold Leaderboard",
            "| Model | Pooled MAE | Pooled RMSE | Pooled WAPE | MASE (vs 1d) | RelMAE (vs 30d) | Bias | Mean Fold MAE ± SD |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in result["leaderboard"]:
        lines.append(
            f"| {row['model']} | {row['pooled_mae']:.4f} | {row['pooled_rmse']:.4f} | "
            f"{row['pooled_wape_pct']:.2f}% | {_fmt_opt(row['pooled_mase_vs_naive_1d'])} | "
            f"{_fmt_opt(row['pooled_rel_mae_vs_30d'])} | {row['pooled_bias']:+.4f} | "
            f"{row['mean_fold_mae']:.4f} ± {row['std_fold_mae']:.4f} |"
        )

    best_ml = result["best_ml_model"]
    lines.extend(
        [
            "",
            "## Rolling-Origin Folds (Exact Same Item-Date Test Rows Across All Methods)",
            f"| Fold | Train Rows | Test Rows | Active SKUs | Test Dates | Croston SBA MAE (WAPE) | 30d Base MAE (WAPE) | {best_ml} MAE (WAPE) |",
            "|---:|---:|---:|---:|---|---:|---:|---:|",
        ]
    )
    for f in result["folds"]:
        m = f["metrics"]
        lines.append(
            f"| {f['fold']} | {f['train_rows']} | {f['test_rows']} | {f['test_sku_count']} | "
            f"`{f['test_date_range'][0]}..{f['test_date_range'][1]}` | "
            f"{m['Croston_SBA']['mae']:.4f} ({m['Croston_SBA']['wape_pct']:.2f}%) | "
            f"{m['Baseline_Rolling_30d']['mae']:.4f} ({m['Baseline_Rolling_30d']['wape_pct']:.2f}%) | "
            f"{m[best_ml]['mae']:.4f} ({m[best_ml]['wape_pct']:.2f}%) |"
        )

    lines.extend(
        [
            "",
            "## Performance by Demand Regime (High-Volume Continuous vs. Intermittent)",
            "| Demand Regime | SKUs | OOF Rows | Zero Days | Croston SBA MAE (WAPE / MASE / Bias) | 30d Base MAE (WAPE / MASE / Bias) | SBA SKUs Won |",
            "|---|---:|---:|---:|---|---|---:|",
        ]
    )
    for reg in result["demand_regime_summary"]:
        sba = reg["croston_sba"]
        b30 = reg["baseline_rolling_30d"]
        lines.append(
            f"| `{reg['demand_regime']}` | {reg['sku_count']} | {reg['oof_rows']} | {reg['zero_demand_pct']:.1f}% | "
            f"{sba['mae']:.4f} ({sba['wape_pct']:.2f}% / {_fmt_opt(sba['mase_vs_naive_1d'])} / {sba['bias']:+.4f}) | "
            f"{b30['mae']:.4f} ({b30['wape_pct']:.2f}% / {_fmt_opt(b30['mase_vs_naive_1d'])} / {b30['bias']:+.4f}) | "
            f"{reg['sba_skus_beating_30d_mae']} / {reg['sku_count']} |"
        )

    lines.extend(
        [
            "",
            f"## Per-Item Results (All {result['sku_count']} Evaluated SKUs, Croston SBA vs. 30d Baseline)",
            "| SKU | Product Name | Regime | OOF Days | Zero Days | Mean Qty | SBA MAE | 30d MAE | RelMAE | SBA WAPE | 30d WAPE | SBA MASE | SBA Bias | SBA Beats 30d |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
        ]
    )
    for row in result["per_sku_metrics"]:
        lines.append(
            f"| `{row['sku']}` | {row['product_name']} | `{row['demand_regime']}` | "
            f"{row['oof_test_days']} | {row['zero_demand_pct']:.1f}% | {row['mean_daily_demand']:.2f} | "
            f"{row['sba_mae']:.4f} | {row['rolling_30d_mae']:.4f} | {_fmt_opt(row['sba_rel_mae_vs_30d'])} | "
            f"{row['sba_wape_pct']:.2f}% | {row['rolling_30d_wape_pct']:.2f}% | "
            f"{_fmt_opt(row['sba_mase_vs_naive_1d'])} | {row['sba_bias']:+.4f} | "
            f"{'Yes' if row['sba_beats_30d_baseline_mae'] else 'No'} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run isolated rolling-origin external public-dataset SKU demand benchmark."
    )
    parser.add_argument("--csv", default=DEFAULT_DATACO_CSV, help="Path to DataCoSupplyChainDataset.csv")
    parser.add_argument("--min-active-days", type=int, default=200)
    parser.add_argument("--n-folds", type=int, default=5)
    parser.add_argument("--min-train-fraction", type=float, default=0.5)
    parser.add_argument("--sba-alpha", type=float, default=DEFAULT_SBA_ALPHA)
    parser.add_argument("--json-out", default=DEFAULT_JSON_OUT)
    parser.add_argument("--md-out", default=DEFAULT_MD_OUT)
    args = parser.parse_args()

    raw_df = load_dataco_csv(args.csv)
    dataset_sha256 = _sha256_file(args.csv)
    result = run_dataco_sku_benchmark(
        raw_df=raw_df,
        min_active_days=args.min_active_days,
        n_folds=args.n_folds,
        min_train_fraction=args.min_train_fraction,
        sba_alpha=args.sba_alpha,
        dataset_label=os.path.basename(args.csv),
        dataset_sha256=dataset_sha256,
    )

    for out_path in (args.json_out, args.md_out):
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    with open(args.md_out, "w", encoding="utf-8") as f:
        f.write(_render_markdown_report(result))

    print(f"\n=== {result['experiment_type']} ({result['evaluation_protocol']}) ===")
    print(f"Dataset: {result['dataset_source']} | SHA-256: {result['dataset_sha256']} | SKUs={result['sku_count']} | OOF Rows={result['total_oof_rows']}")
    print(result["disclaimer"])
    print(f"SBA Policy: {result['sba_parameter_policy']}")
    for row in result["leaderboard"]:
        print(
            f"  {row['model']:22s} | MAE={row['pooled_mae']:.4f} | WAPE={row['pooled_wape_pct']:.2f}% | "
            f"MASE={_fmt_opt(row['pooled_mase_vs_naive_1d'])} | RelMAE30={_fmt_opt(row['pooled_rel_mae_vs_30d'])} | "
            f"Bias={row['pooled_bias']:+.4f}"
        )
    print("\n--- Rolling-Origin Folds ---")
    for f in result["folds"]:
        m = f["metrics"]
        print(
            f"  Fold {f['fold']}: train={f['train_rows']}, test={f['test_rows']}, skus={f['test_sku_count']}, "
            f"dates={f['test_date_range'][0]}..{f['test_date_range'][1]} | "
            f"SBA MAE={m['Croston_SBA']['mae']:.4f} ({m['Croston_SBA']['wape_pct']:.2f}%) vs "
            f"30d MAE={m['Baseline_Rolling_30d']['mae']:.4f} ({m['Baseline_Rolling_30d']['wape_pct']:.2f}%)"
        )
    print("\n--- Demand Regime Breakdown (Croston SBA vs 30d Baseline) ---")
    for reg in result["demand_regime_summary"]:
        sba = reg["croston_sba"]
        b30 = reg["baseline_rolling_30d"]
        print(
            f"  {reg['demand_regime']:24s} ({reg['sku_count']:2d} SKUs, {reg['oof_rows']} rows, SBA won {reg['sba_skus_beating_30d_mae']}/{reg['sku_count']}) | "
            f"SBA MAE={sba['mae']:.4f} (WAPE={sba['wape_pct']:.2f}%, MASE={_fmt_opt(sba['mase_vs_naive_1d'])}, Bias={sba['bias']:+.4f}) vs "
            f"30d MAE={b30['mae']:.4f} (WAPE={b30['wape_pct']:.2f}%, MASE={_fmt_opt(b30['mase_vs_naive_1d'])}, Bias={b30['bias']:+.4f})"
        )
    u_all = result["sba_vs_rolling_30d"]["paired_uncertainty"]["overall"]
    print("\n--- Paired SKU-Level Bootstrap Uncertainty (SBA MAE - 30d MAE) ---")
    for label, u in [("all_skus", u_all)] + list(
        result["sba_vs_rolling_30d"]["paired_uncertainty"]["by_regime"].items()
    ):
        print(
            f"  {label:24s} ({u['sku_count']:2d} SKUs): mean_diff={u['mean_paired_mae_diff']:+.4f} "
            f"95%CI=[{u['mean_paired_mae_diff_ci95'][0]:+.4f}, {u['mean_paired_mae_diff_ci95'][1]:+.4f}], "
            f"pooled_diff={u['pooled_oof_mae_diff']:+.4f} "
            f"95%CI=[{u['pooled_oof_mae_diff_ci95'][0]:+.4f}, {u['pooled_oof_mae_diff_ci95'][1]:+.4f}]"
        )
    print(f"\n[SAVED] JSON -> {args.json_out}")
    print(f"[SAVED] MD   -> {args.md_out}\n")


if __name__ == "__main__":
    main()
