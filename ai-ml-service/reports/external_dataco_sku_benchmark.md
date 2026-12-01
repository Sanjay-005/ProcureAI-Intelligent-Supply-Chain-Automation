# External Public Dataset SKU Benchmark (Rolling-Origin + Croston SBA)

> **Experiment Type:** `EXTERNAL_PUBLIC_BENCHMARK`  
> **Provenance:** `EXTERNAL_PUBLIC_DATASET`  
> **Target:** daily ordered units (order-demand proxy from retail orders, not factory demand)  
> **Horizon:** Rolling 1-day-ahead forecasting: each calendar day t is predicted using strictly prior observations (0..t-1); zero-fill occurs only inside each SKU's observed active span.  
> **Is Real Factory History:** `False`  
> **Connected to Live Reordering:** `False`  
> **Notice:** External public dataset experiment (Kaggle DataCo item-level Product Card Id, target = daily ordered units / order-demand proxy) — NOT ABC Electronics component demand, NOT factory accuracy, and NOT connected to live reordering.

## Dataset, Parameter, & Metric Assumptions
- **Dataset Source:** `DataCoSupplyChainDataset.csv` (item-level Product Card Id daily ordered units)
- **Dataset SHA-256:** `fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6`
- **Evaluation Protocol:** `5-fold expanding-window rolling-origin chronological CV (rolling 1-day-ahead)` (`total_oof_rows=19507`)
- **Croston SBA Parameter:** Fixed literature smoothing alpha=0.1 (bias correction 1 - alpha/2 = 0.95); not tuned on test folds.
- **Date Field Used:** order date (DateOrders) floored to calendar day (not shipping date)
- **Quantity Field Used:** Order Item Quantity (raw negative/zero lines: `0`, null lines: `0`)
- **Returns & Cancellations:** DataCo Order Item Quantity contains only positive integers (no negative return lines). CANCELED and SUSPECTED_FRAUD order lines are excluded when Order Status is present. Excluded counts: `{'CANCELED': 3692, 'SUSPECTED_FRAUD': 4062}` (retained `172765` / `180519` raw order lines).
- **Absent `(item, date)` Handling:** An absent (Product Card Id, demand_date) row means zero orders were placed on that day—it cannot distinguish true zero demand from stockouts or unlisted periods. Zeros are filled only inside each SKU's observed [first_order_date, last_order_date] active span, not before catalog entry or after catalog exit.
- **SKU Selection Scope:** Results apply strictly to the 54 SKUs with >= 200 active days (excluding 64 sparser/shorter-lived SKUs out of 118 total items).
- **Intermittent Metric Limitations:** MAPE is undefined on zero-order days (71.6% of intermittent SKU-days) and is excluded. For intermittent demand, daily point-MAE and WAPE penalize any smooth non-zero rate estimator (both 30-day moving average and Croston SBA) on zero days and spike days alike, yielding WAPE > 100% even when mean bias is near zero; a trivial zero-everywhere forecast can achieve lower MAE while badly under-forecasting demand. Therefore MASE (relative to 1-day naive MAE), Relative MAE vs. 30d baseline, and Bias (mean error) are reported alongside MAE, RMSE, and WAPE.

## Croston SBA vs. 30-Day Moving Average Summary
- **Pooled MAE:** `Croston_SBA = 2.8910` vs. `Baseline_Rolling_30d = 2.8724` (`RelMAE = 1.0065`, `MASE vs 1d Naive = 0.7808`)
- **Pooled WAPE / Bias:** `WAPE = 32.73%`, `Bias (mean error) = -0.4105`
- **Folds Won by Croston SBA vs. 30d Baseline:** `0 / 5`
- **SKUs Won by Croston SBA vs. 30d Baseline:** `39 / 54`

## Paired SKU-Level Uncertainty (`Croston_SBA MAE - Baseline_Rolling_30d MAE`)
- **Method:** Paired SKU-level percentile bootstrap (10000 resamples of SKUs with replacement, seed=42)
- **Interpretation Rule:** Croston_SBA MAE - Baseline_Rolling_30d MAE (negative favors Croston_SBA)

| Scope | SKUs | OOF Rows | SBA / 30d Wins | Mean Paired MAE Diff (95% CI) | Median Paired Diff | Pooled OOF MAE Diff (95% CI) | CI Includes 0? |
|---|---:|---:|---:|---|---:|---|:---:|
| All selected SKUs | 54 | 19507 | 39 / 15 | +0.0097 ([-0.0081, +0.0302]) | -0.0126 | +0.0186 ([-0.0051, +0.0447]) | Yes |
| `continuous_high_volume` | 9 | 4491 | 1 / 8 | +0.1266 ([+0.0474, +0.2005]) | +0.1385 | +0.1266 ([+0.0474, +0.2005]) | No |
| `intermittent` | 45 | 15016 | 38 / 7 | -0.0137 ([-0.0191, -0.0081]) | -0.0162 | -0.0136 ([-0.0191, -0.0080]) | No |

- **All selected SKUs Uncertainty Note:** 95% SKU-bootstrap CI includes 0; difference between Croston_SBA and Baseline_Rolling_30d is statistically uncertain / not a reliable win.
- **`continuous_high_volume` Uncertainty Note:** 95% SKU-bootstrap CI is strictly above 0 (30d baseline MAE is 0.1266 lower per SKU on average; Croston_SBA underperforms here).
- **`intermittent` Uncertainty Note:** 95% SKU-bootstrap CI is strictly below 0 (SBA MAE is 0.0137 lower per SKU on average), though absolute daily-unit savings are small and limited to this retail proxy.

## Pooled Out-of-Fold & Cross-Fold Leaderboard
| Model | Pooled MAE | Pooled RMSE | Pooled WAPE | MASE (vs 1d) | RelMAE (vs 30d) | Bias | Mean Fold MAE ± SD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline_Rolling_30d | 2.8724 | 5.5243 | 32.52% | 0.7757 | 1.0000 | +0.0038 | 3.7804 ± 2.0344 |
| Ridge | 2.8787 | 5.5270 | 32.59% | 0.7774 | 1.0022 | -0.0038 | 3.7852 ± 2.0331 |
| RandomForest | 2.8809 | 5.5283 | 32.62% | 0.7780 | 1.0030 | +0.0288 | 3.7937 ± 2.0342 |
| HistGradientBoosting | 2.8874 | 5.5358 | 32.69% | 0.7798 | 1.0052 | +0.0177 | 3.7876 ± 2.0068 |
| Croston_SBA | 2.8910 | 5.6304 | 32.73% | 0.7808 | 1.0065 | -0.4105 | 3.8174 ± 2.0798 |
| Baseline_Rolling_7d | 2.9854 | 5.8112 | 33.80% | 0.8063 | 1.0394 | +0.0028 | 3.9501 ± 2.1567 |
| Baseline_Naive_1d | 3.7028 | 7.7805 | 41.92% | 1.0000 | 1.2891 | +0.0035 | 5.0867 ± 3.1058 |

## Rolling-Origin Folds (Exact Same Item-Date Test Rows Across All Methods)
| Fold | Train Rows | Test Rows | Active SKUs | Test Dates | Croston SBA MAE (WAPE) | 30d Base MAE (WAPE) | Ridge MAE (WAPE) |
|---:|---:|---:|---:|---|---:|---:|---:|
| 1 | 26890 | 5400 | 54 | `2016-05-22..2016-08-29` | 2.3999 (36.37%) | 2.3832 (36.12%) | 2.3924 (36.26%) |
| 2 | 32290 | 5400 | 54 | `2016-08-30..2016-12-07` | 2.5484 (37.53%) | 2.5359 (37.34%) | 2.5535 (37.60%) |
| 3 | 37690 | 5400 | 54 | `2016-12-08..2017-03-17` | 2.5117 (36.99%) | 2.5022 (36.85%) | 2.4994 (36.81%) |
| 4 | 43090 | 2416 | 54 | `2017-03-18..2017-06-25` | 3.7719 (27.97%) | 3.7557 (27.85%) | 3.7511 (27.81%) |
| 5 | 45506 | 891 | 9 | `2017-06-26..2017-10-02` | 7.8550 (22.76%) | 7.7249 (22.38%) | 7.7294 (22.40%) |

## Performance by Demand Regime (High-Volume Continuous vs. Intermittent)
| Demand Regime | SKUs | OOF Rows | Zero Days | Croston SBA MAE (WAPE / MASE / Bias) | 30d Base MAE (WAPE / MASE / Bias) | SBA SKUs Won |
|---|---:|---:|---:|---|---|---:|
| `continuous_high_volume` | 9 | 4491 | 0.0% | 7.7844 (22.22% / 0.7225 / -1.7156) | 7.6578 (21.86% / 0.7108 / +0.0289) | 1 / 9 |
| `intermittent` | 45 | 15016 | 71.6% | 1.4275 (142.94% / 0.8990 / -0.0201) | 1.4411 (144.31% / 0.9076 / -0.0037) | 38 / 45 |

## Per-Item Results (All 54 Evaluated SKUs, Croston SBA vs. 30d Baseline)
| SKU | Product Name | Regime | OOF Days | Zero Days | Mean Qty | SBA MAE | 30d MAE | RelMAE | SBA WAPE | 30d WAPE | SBA MASE | SBA Bias | SBA Beats 30d |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| `DATACO-SKU-365` | Perfect Fitness Perfect Rip Deck | `continuous_high_volume` | 499 | 0.0% | 70.06 | 12.8816 | 12.5931 | 1.0229 | 18.39% | 17.98% | 0.7258 | -3.3275 | No |
| `DATACO-SKU-502` | Nike Men's Dri-FIT Victory Golf Polo | `continuous_high_volume` | 499 | 0.0% | 60.08 | 12.7549 | 12.5287 | 1.0181 | 21.23% | 20.85% | 0.7089 | -2.9931 | No |
| `DATACO-SKU-1014` | O'Brien Men's Neoprene Life Vest | `continuous_high_volume` | 499 | 0.0% | 54.51 | 11.8620 | 11.6373 | 1.0193 | 21.76% | 21.35% | 0.7150 | -2.6005 | No |
| `DATACO-SKU-191` | Nike Men's Free 5.0+ Running Shoe | `continuous_high_volume` | 499 | 0.0% | 34.72 | 9.8494 | 9.6445 | 1.0212 | 28.37% | 27.78% | 0.6930 | -1.8114 | No |
| `DATACO-SKU-627` | Under Armour Girls' Toddler Spine Surge Runni | `continuous_high_volume` | 499 | 0.0% | 29.93 | 8.7665 | 8.8721 | 0.9881 | 29.29% | 29.64% | 0.7286 | -1.4613 | Yes |
| `DATACO-SKU-403` | Nike Men's CJ Elite 2 TD Football Cleat | `continuous_high_volume` | 499 | 0.0% | 21.43 | 4.0402 | 3.9017 | 1.0355 | 18.85% | 18.21% | 0.7718 | -1.0454 | No |
| `DATACO-SKU-1004` | Field & Stream Sportsman 16 Gun Fire Safe | `continuous_high_volume` | 499 | 0.0% | 16.51 | 3.4526 | 3.4034 | 1.0145 | 20.91% | 20.62% | 0.7702 | -0.8484 | No |
| `DATACO-SKU-1073` | Pelican Sunstream 100 Kayak | `continuous_high_volume` | 499 | 0.0% | 14.79 | 3.3998 | 3.3274 | 1.0217 | 22.99% | 22.50% | 0.7590 | -0.6983 | No |
| `DATACO-SKU-957` | Diamondback Women's Serene Classic Comfort Bi | `continuous_high_volume` | 499 | 0.0% | 13.21 | 3.0530 | 3.0124 | 1.0135 | 23.11% | 22.80% | 0.7272 | -0.6542 | No |
| `DATACO-SKU-977` | ENO Atlas Hammock Straps | `intermittent` | 332 | 69.0% | 1.19 | 1.6203 | 1.6450 | 0.9850 | 135.84% | 137.91% | 0.8089 | -0.1044 | Yes |
| `DATACO-SKU-823` | Titleist Pro V1x High Numbers Personalized Go | `intermittent` | 335 | 70.7% | 1.16 | 1.5995 | 1.6504 | 0.9692 | 137.75% | 142.13% | 0.8465 | -0.1002 | Yes |
| `DATACO-SKU-885` | Team Golf St. Louis Cardinals Putter Grip | `intermittent` | 336 | 72.0% | 1.14 | 1.6761 | 1.6375 | 1.0236 | 147.43% | 144.03% | 1.0315 | +0.0879 | No |
| `DATACO-SKU-116` | Nike Men's Comfort 2 Slide | `intermittent` | 334 | 68.3% | 1.13 | 1.5874 | 1.5852 | 1.0014 | 139.89% | 139.70% | 0.9205 | +0.0214 | No |
| `DATACO-SKU-642` | Columbia Men's PFG Anchor Tough T-Shirt | `intermittent` | 335 | 69.6% | 1.13 | 1.5779 | 1.6004 | 0.9859 | 139.47% | 141.46% | 0.9145 | -0.0313 | Yes |
| `DATACO-SKU-249` | Under Armour Women's Micro G Skulpt Running S | `intermittent` | 336 | 71.4% | 1.12 | 1.5944 | 1.6322 | 0.9768 | 142.10% | 145.47% | 0.9415 | -0.0452 | Yes |
| `DATACO-SKU-906` | Team Golf Tennessee Volunteers Putter Grip | `intermittent` | 325 | 70.2% | 1.11 | 1.5687 | 1.5849 | 0.9898 | 141.62% | 143.08% | 0.9337 | +0.0170 | Yes |
| `DATACO-SKU-893` | Team Golf Pittsburgh Steelers Putter Grip | `intermittent` | 335 | 71.9% | 1.10 | 1.5800 | 1.5430 | 1.0240 | 144.22% | 140.84% | 0.9079 | -0.0203 | No |
| `DATACO-SKU-44` | adidas Men's F10 Messi TRX FG Soccer Cleat | `intermittent` | 335 | 70.4% | 1.09 | 1.5437 | 1.5492 | 0.9965 | 141.29% | 141.79% | 0.9334 | -0.0495 | Yes |
| `DATACO-SKU-703` | Top Flite Women's 2014 XL Hybrid | `intermittent` | 335 | 67.8% | 1.09 | 1.4918 | 1.5069 | 0.9900 | 137.30% | 138.68% | 0.8646 | -0.0077 | Yes |
| `DATACO-SKU-93` | Under Armour Men's Tech II T-Shirt | `intermittent` | 332 | 67.8% | 1.07 | 1.4386 | 1.4607 | 0.9848 | 134.54% | 136.61% | 0.8483 | -0.0521 | Yes |
| `DATACO-SKU-825` | Bridgestone e6 Straight Distance NFL Tennesse | `intermittent` | 318 | 71.7% | 1.05 | 1.4873 | 1.5349 | 0.9690 | 141.19% | 145.70% | 0.9044 | -0.0734 | Yes |
| `DATACO-SKU-818` | Titleist Pro V1x Golf Balls | `intermittent` | 332 | 71.7% | 1.04 | 1.4972 | 1.5338 | 0.9761 | 143.66% | 147.18% | 0.9633 | -0.0397 | Yes |
| `DATACO-SKU-917` | Glove It Women's Mod Oval 3-Zip Carry All Gol | `intermittent` | 336 | 70.5% | 1.04 | 1.4886 | 1.4944 | 0.9961 | 143.73% | 144.29% | 0.9228 | +0.0048 | Yes |
| `DATACO-SKU-172` | Nike Women's Tempo Shorts | `intermittent` | 336 | 69.0% | 1.03 | 1.4156 | 1.4451 | 0.9796 | 137.07% | 139.93% | 0.8695 | -0.0546 | Yes |
| `DATACO-SKU-565` | adidas Youth Germany Black/Red Away Match Soc | `intermittent` | 334 | 70.1% | 1.03 | 1.4405 | 1.4433 | 0.9981 | 140.27% | 140.54% | 0.8796 | -0.0463 | Yes |
| `DATACO-SKU-564` | Nike Men's Deutschland Weltmeister Winners Bl | `intermittent` | 335 | 72.2% | 1.02 | 1.4547 | 1.4548 | 0.9999 | 142.91% | 142.92% | 0.8942 | -0.0274 | Yes |
| `DATACO-SKU-835` | Bridgestone e6 Straight Distance NFL Carolina | `intermittent` | 331 | 70.7% | 1.02 | 1.4689 | 1.4747 | 0.9961 | 143.42% | 143.99% | 0.9368 | +0.0414 | Yes |
| `DATACO-SKU-828` | Bridgestone e6 Straight Distance NFL San Dieg | `intermittent` | 335 | 72.8% | 1.01 | 1.4831 | 1.4993 | 0.9892 | 146.99% | 148.60% | 0.8904 | -0.0009 | Yes |
| `DATACO-SKU-897` | Team Golf New England Patriots Putter Grip | `intermittent` | 336 | 70.2% | 1.01 | 1.4205 | 1.4321 | 0.9918 | 139.96% | 141.11% | 0.8921 | -0.0304 | Yes |
| `DATACO-SKU-926` | Glove It Imperial Golf Towel | `intermittent` | 336 | 70.8% | 1.01 | 1.4142 | 1.4177 | 0.9976 | 140.59% | 140.93% | 0.9086 | -0.0151 | Yes |
| `DATACO-SKU-775` | Clicgear 8.0 Shoe Brush | `intermittent` | 333 | 72.7% | 1.00 | 1.4355 | 1.4562 | 0.9858 | 143.99% | 146.05% | 0.8723 | -0.0635 | Yes |
| `DATACO-SKU-37` | adidas Kids' F5 Messi FG Soccer Cleat | `intermittent` | 336 | 71.1% | 0.99 | 1.3999 | 1.4166 | 0.9883 | 142.11% | 143.80% | 0.9445 | -0.0287 | Yes |
| `DATACO-SKU-804` | Glove It Women's Imperial Golf Glove | `intermittent` | 333 | 73.0% | 0.99 | 1.4320 | 1.4613 | 0.9800 | 144.51% | 147.45% | 0.8608 | -0.0455 | Yes |
| `DATACO-SKU-822` | Titleist Pro V1x High Numbers Golf Balls | `intermittent` | 336 | 71.4% | 0.99 | 1.3669 | 1.4155 | 0.9657 | 138.34% | 143.25% | 0.7617 | -0.0943 | Yes |
| `DATACO-SKU-905` | Team Golf Texas Longhorns Putter Grip | `intermittent` | 335 | 69.3% | 0.99 | 1.3694 | 1.3775 | 0.9941 | 138.18% | 139.00% | 0.9638 | -0.0138 | Yes |
| `DATACO-SKU-276` | Under Armour Women's Ignite Slide | `intermittent` | 333 | 73.9% | 0.98 | 1.4373 | 1.3997 | 1.0268 | 146.81% | 142.98% | 0.8929 | +0.0029 | No |
| `DATACO-SKU-728` | LIJA Women's Eyelet Sleeveless Golf Polo | `intermittent` | 333 | 70.0% | 0.98 | 1.3794 | 1.4097 | 0.9785 | 140.47% | 143.56% | 0.8247 | -0.0049 | Yes |
| `DATACO-SKU-282` | Under Armour Women's Ignite PIP VI Slide | `intermittent` | 336 | 71.4% | 0.97 | 1.3915 | 1.3995 | 0.9943 | 143.42% | 144.24% | 0.9114 | -0.0231 | Yes |
| `DATACO-SKU-771` | Clicgear Rovic Cooler Bag | `intermittent` | 336 | 69.0% | 0.97 | 1.3731 | 1.3831 | 0.9927 | 141.52% | 142.56% | 0.9943 | +0.0180 | Yes |
| `DATACO-SKU-778` | Bag Boy Beverage Holder | `intermittent` | 332 | 71.7% | 0.97 | 1.3800 | 1.3935 | 0.9903 | 142.73% | 144.12% | 0.9182 | -0.0405 | Yes |
| `DATACO-SKU-792` | Hirzl Men's Hybrid Golf Glove | `intermittent` | 335 | 71.9% | 0.97 | 1.4168 | 1.4274 | 0.9926 | 145.59% | 146.68% | 0.9270 | +0.0006 | Yes |
| `DATACO-SKU-793` | Hirzl Women's Hybrid Golf Glove | `intermittent` | 335 | 71.0% | 0.94 | 1.3492 | 1.3676 | 0.9866 | 143.49% | 145.44% | 0.8880 | +0.0111 | Yes |
| `DATACO-SKU-135` | Nike Dri-FIT Crew Sock 6 Pack | `intermittent` | 334 | 71.6% | 0.93 | 1.3384 | 1.3633 | 0.9817 | 143.74% | 146.41% | 0.8869 | -0.0150 | Yes |
| `DATACO-SKU-797` | Hirzl Women's Soffft Flex Golf Glove | `intermittent` | 335 | 75.5% | 0.93 | 1.4228 | 1.4189 | 1.0027 | 153.75% | 153.33% | 0.9909 | +0.0216 | No |
| `DATACO-SKU-235` | Under Armour Hustle Storm Medium Duffle Bag | `intermittent` | 332 | 73.2% | 0.92 | 1.3655 | 1.3831 | 0.9873 | 148.64% | 150.56% | 0.9504 | +0.0161 | Yes |
| `DATACO-SKU-821` | Titleist Pro V1 High Numbers Personalized Gol | `intermittent` | 335 | 71.0% | 0.92 | 1.3263 | 1.3549 | 0.9789 | 144.25% | 147.37% | 0.8336 | +0.0397 | Yes |
| `DATACO-SKU-810` | Glove It Women's Mod Oval Golf Glove | `intermittent` | 336 | 71.7% | 0.90 | 1.2846 | 1.2991 | 0.9889 | 142.45% | 144.06% | 0.8381 | -0.0360 | Yes |
| `DATACO-SKU-134` | Nike Women's Legend V-Neck T-Shirt | `intermittent` | 336 | 73.5% | 0.89 | 1.3103 | 1.3051 | 1.0040 | 146.75% | 146.17% | 0.9249 | -0.0040 | No |
| `DATACO-SKU-567` | adidas Men's Germany Black Crest Away Tee | `intermittent` | 326 | 73.0% | 0.89 | 1.2881 | 1.3072 | 0.9854 | 145.30% | 147.45% | 0.9189 | -0.0234 | Yes |
| `DATACO-SKU-572` | TYR Boys' Team Digi Jammer | `intermittent` | 332 | 70.5% | 0.89 | 1.2506 | 1.2763 | 0.9799 | 140.75% | 143.64% | 0.8422 | -0.0247 | Yes |
| `DATACO-SKU-886` | Team Golf San Francisco Giants Putter Grip | `intermittent` | 334 | 75.7% | 0.89 | 1.2775 | 1.2967 | 0.9852 | 144.15% | 146.32% | 0.8585 | -0.0914 | Yes |
| `DATACO-SKU-924` | Glove It Urban Brick Golf Towel | `intermittent` | 332 | 75.6% | 0.89 | 1.3526 | 1.3563 | 0.9973 | 152.23% | 152.64% | 0.8554 | +0.0089 | Yes |
| `DATACO-SKU-278` | Under Armour Men's Compression EV SL Slide | `intermittent` | 336 | 75.3% | 0.83 | 1.2452 | 1.2643 | 0.9849 | 150.50% | 152.81% | 0.9402 | -0.0160 | Yes |
| `DATACO-SKU-273` | Under Armour Kids' Mercenary Slide | `intermittent` | 336 | 78.9% | 0.75 | 1.2003 | 1.1997 | 1.0005 | 160.03% | 159.96% | 0.9467 | +0.0230 | No |
