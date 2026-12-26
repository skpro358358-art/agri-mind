# Backtest report


Generated 2026-12-26 19:40 UTC · origins 2024-01-01 → 2026-09-01 every 120 days · horizons [1, 3, 7, 15, 30, 60, 90] days · 58 market groups

## Champion per target and horizon

| target | horizon | champion | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|
| price | 1 | lightgbm | 39.4 | 83% | 63% |
| price | 3 | xgboost | 67.3 | 80% | 44% |
| price | 7 | lightgbm | 88.3 | 81% | 46% |
| price | 15 | lightgbm | 113.9 | 77% | 50% |
| price | 30 | lightgbm | 148.3 | 76% | 56% |
| price | 60 | lightgbm | 196.1 | 71% | 64% |
| price | 90 | lightgbm | 235.6 | 72% | 64% |

## LightGBM skill vs 'tomorrow = today' (pinball loss, higher is better)

| target | horizon | pinball_skill_% |
|---|---|---|
| price | 1 | +12.7% |
| price | 3 | +8.1% |
| price | 7 | +7.4% |
| price | 15 | +6.2% |
| price | 30 | +10.5% |
| price | 60 | +12.2% |
| price | 90 | +18.3% |

## All models

| target | horizon | model | n | MAPE | sMAPE | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|---|---|---|
| price | 1 | catboost | 47,375 | 7.1 | 6.4 | 41.4 | 80% | 62% |
| price | 1 | ensemble | 47,375 | 6.9 | 6.2 | 39.6 | 81% | 63% |
| price | 1 | lightgbm | 47,375 | 6.9 | 6.1 | 39.4 | 83% | 63% |
| price | 1 | persistence | 47,375 | 6.9 | 6.1 | 45.2 | 80% | 63% |
| price | 1 | seasonal_naive | 47,375 | 11.1 | 9.7 | 75.3 | 80% | 56% |
| price | 1 | xgboost | 47,375 | 6.9 | 6.1 | 39.3 | 83% | 64% |
| price | 3 | catboost | 46,768 | 13.1 | 11.8 | 71.8 | 81% | 42% |
| price | 3 | ensemble | 46,768 | 12.6 | 11.3 | 67.3 | 81% | 44% |
| price | 3 | lightgbm | 46,768 | 12.5 | 11.2 | 67.4 | 80% | 44% |
| price | 3 | persistence | 46,768 | 12.6 | 11.4 | 73.4 | 81% | 33% |
| price | 3 | seasonal_naive | 46,768 | 19.3 | 16.7 | 118.2 | 80% | 37% |
| price | 3 | xgboost | 46,768 | 12.5 | 11.2 | 67.3 | 80% | 44% |
| price | 7 | catboost | 46,397 | 17.5 | 15.6 | 95.6 | 80% | 47% |
| price | 7 | ensemble | 46,397 | 16.7 | 15.1 | 89.0 | 80% | 46% |
| price | 7 | lightgbm | 46,397 | 16.4 | 14.9 | 88.3 | 81% | 46% |
| price | 7 | persistence | 46,397 | 17.0 | 15.4 | 95.3 | 81% | 21% |
| price | 7 | seasonal_naive | 46,397 | 25.6 | 21.9 | 151.2 | 81% | 37% |
| price | 7 | xgboost | 46,397 | 16.9 | 15.3 | 90.2 | 78% | 45% |
| price | 15 | catboost | 45,901 | 20.9 | 19.3 | 119.4 | 77% | 51% |
| price | 15 | ensemble | 45,901 | 20.3 | 18.9 | 113.5 | 77% | 50% |
| price | 15 | lightgbm | 45,901 | 20.2 | 19.0 | 113.9 | 77% | 50% |
| price | 15 | persistence | 45,901 | 21.7 | 19.7 | 121.4 | 82% | 15% |
| price | 15 | seasonal_naive | 45,901 | 31.0 | 26.3 | 185.9 | 83% | 41% |
| price | 15 | xgboost | 45,901 | 20.8 | 19.3 | 114.8 | 75% | 49% |
| price | 30 | catboost | 44,895 | 26.0 | 24.6 | 151.1 | 78% | 59% |
| price | 30 | ensemble | 44,895 | 25.2 | 24.3 | 147.9 | 75% | 57% |
| price | 30 | lightgbm | 44,895 | 25.0 | 24.5 | 148.3 | 76% | 56% |
| price | 30 | persistence | 44,895 | 28.8 | 26.5 | 165.7 | 83% | 10% |
| price | 30 | seasonal_naive | 44,895 | 39.1 | 33.1 | 235.2 | 85% | 45% |
| price | 30 | xgboost | 44,895 | 26.1 | 25.2 | 156.2 | 73% | 54% |
| price | 60 | catboost | 42,919 | 31.8 | 32.6 | 197.7 | 70% | 59% |
| price | 60 | ensemble | 42,919 | 30.2 | 30.9 | 193.5 | 70% | 62% |
| price | 60 | lightgbm | 42,919 | 30.9 | 31.8 | 196.1 | 71% | 64% |
| price | 60 | persistence | 42,919 | 39.5 | 36.4 | 223.4 | 85% | 6% |
| price | 60 | seasonal_naive | 42,919 | 54.0 | 43.9 | 315.1 | 89% | 49% |
| price | 60 | xgboost | 42,919 | 30.7 | 30.9 | 200.4 | 72% | 64% |
| price | 90 | catboost | 41,217 | 37.8 | 39.1 | 268.3 | 67% | 66% |
| price | 90 | ensemble | 41,217 | 38.5 | 37.9 | 244.6 | 69% | 67% |
| price | 90 | lightgbm | 41,217 | 40.5 | 39.4 | 235.6 | 72% | 64% |
| price | 90 | persistence | 41,217 | 50.2 | 46.2 | 288.2 | 87% | 4% |
| price | 90 | seasonal_naive | 41,217 | 72.3 | 53.4 | 390.2 | 88% | 51% |
| price | 90 | xgboost | 41,217 | 39.4 | 36.8 | 235.3 | 72% | 73% |

Metric guide: MAPE/sMAPE = typical % error of the P50; pinball = quality of the whole P10–P90 range (lower is better); coverage_80 = how often the actual fell inside P10–P90 (target ≈ 80%); direction_acc = Up/Down/Stable (±3%) called correctly.

## Direction confidence: stated vs what happened

Confidence shown in the app is the observed rate (isotonic fit per horizon), not the stated one.

| target   |   horizon | model    | stated   |     n |   mean_stated |   observed |
|:---------|----------:|:---------|:---------|------:|--------------:|-----------:|
| price    |         1 | lightgbm | 0%-20%   |  9833 |         0.157 |      0.352 |
| price    |         1 | lightgbm | 20%-40%  | 18979 |         0.283 |      0.542 |
| price    |         1 | lightgbm | 40%-60%  |  6767 |         0.488 |      0.733 |
| price    |         1 | lightgbm | 60%-80%  |  4159 |         0.691 |      0.881 |
| price    |         1 | lightgbm | 80%-100% |  7637 |         0.965 |      0.975 |
| price    |         3 | xgboost  | 0%-20%   | 16557 |         0.144 |      0.317 |
| price    |         3 | xgboost  | 20%-40%  |  8312 |         0.262 |      0.478 |
| price    |         3 | xgboost  | 40%-60%  | 13892 |         0.537 |      0.467 |
| price    |         3 | xgboost  | 60%-80%  |  6972 |         0.671 |      0.577 |
| price    |         3 | xgboost  | 80%-100% |  1035 |         0.875 |      0.743 |
| price    |         7 | lightgbm | 0%-20%   | 11108 |         0.12  |      0.232 |
| price    |         7 | lightgbm | 20%-40%  |  1232 |         0.25  |      0.376 |
| price    |         7 | lightgbm | 40%-60%  | 16974 |         0.546 |      0.46  |
| price    |         7 | lightgbm | 60%-80%  | 15173 |         0.678 |      0.604 |
| price    |         7 | lightgbm | 80%-100% |  1910 |         0.845 |      0.795 |
| price    |        15 | lightgbm | 0%-20%   |  7541 |         0.092 |      0.181 |
| price    |        15 | lightgbm | 20%-40%  |   806 |         0.263 |      0.161 |
| price    |        15 | lightgbm | 40%-60%  | 15767 |         0.546 |      0.486 |
| price    |        15 | lightgbm | 60%-80%  | 15632 |         0.68  |      0.613 |
| price    |        15 | lightgbm | 80%-100% |  6155 |         0.905 |      0.714 |
| price    |        30 | lightgbm | 0%-20%   |  5267 |         0.079 |      0.105 |
| price    |        30 | lightgbm | 20%-40%  |   213 |         0.248 |      0.014 |
| price    |        30 | lightgbm | 40%-60%  | 15122 |         0.548 |      0.51  |
| price    |        30 | lightgbm | 60%-80%  | 15767 |         0.681 |      0.649 |
| price    |        30 | lightgbm | 80%-100% |  8526 |         0.926 |      0.759 |
| price    |        60 | lightgbm | 0%-20%   |  3388 |         0.059 |      0.078 |
| price    |        60 | lightgbm | 20%-40%  |     8 |         0.251 |      0     |
| price    |        60 | lightgbm | 40%-60%  | 11926 |         0.548 |      0.585 |
| price    |        60 | lightgbm | 60%-80%  | 16089 |         0.691 |      0.692 |
| price    |        60 | lightgbm | 80%-100% | 11508 |         0.921 |      0.807 |
| price    |        90 | lightgbm | 0%-20%   |  2392 |         0.051 |      0.046 |
| price    |        90 | lightgbm | 20%-40%  |     4 |         0.277 |      0     |
| price    |        90 | lightgbm | 40%-60%  |  8898 |         0.547 |      0.513 |
| price    |        90 | lightgbm | 60%-80%  | 17249 |         0.703 |      0.647 |
| price    |        90 | lightgbm | 80%-100% | 12674 |         0.909 |      0.845 |

## Champions re-selected with the WAPE path (27 Dec 2026)

| target   |   horizon | champion   |   pinball |   coverage_80 |   direction_acc | calibrated   |
|:---------|----------:|:-----------|----------:|--------------:|----------------:|:-------------|
| price    |         1 | lightgbm   |   39.4404 |       83.4934 |         62.9383 | True         |
| price    |         3 | xgboost    |   67.3298 |       80.3584 |         43.8398 | True         |
| price    |         7 | lightgbm   |   88.3118 |       80.5052 |         46.4017 | True         |
| price    |        15 | lightgbm   |  113.855  |       77.2293 |         50.3845 | True         |
| price    |        30 | lightgbm   |  148.285  |       76.18   |         55.6432 | True         |
| price    |        60 | ensemble   |  193.539  |       70.0016 |         62.4525 | True         |
| price    |        90 | xgboost    |  235.333  |       72.3221 |         72.5308 | True         |
