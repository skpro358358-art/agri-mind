# Backtest report


Generated 2026-12-27 05:11 UTC · reselected_from: saved predictions

## Champion per target and horizon

| target | horizon | champion | pinball | coverage_80 | direction_acc | model_tested | baseline | gain_pct | gain_lo | gain_hi | served_by_rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| price | 1 | persistence | 45.2 | 80% | 63% | lightgbm | persistence | 0.09 | 0.01 | 0.17 | baseline |
| price | 3 | persistence | 73.4 | 81% | 33% | xgboost | persistence | 0.21 | -0.78 | 1.18 | baseline |
| price | 7 | persistence | 95.3 | 81% | 21% | lightgbm | persistence | 1.38 | -0.7 | 3.13 | baseline |
| price | 15 | lightgbm | 113.9 | 77% | 50% | lightgbm | persistence | 4.23 | 2.2 | 6.2 | model |
| price | 30 | lightgbm | 148.3 | 76% | 56% | lightgbm | persistence | 10.37 | 7.95 | 12.52 | model |
| price | 60 | ensemble | 193.5 | 70% | 62% | ensemble | persistence | 18.37 | 15.52 | 21.23 | model |
| price | 90 | xgboost | 235.3 | 72% | 73% | xgboost | persistence | 21.65 | 18.66 | 24.78 | model |

Served only if WAPE is at least 2% lower than the best baseline and the lower end of the 90% range of that gain (bootstrap over forecast date x market blocks) is above zero; otherwise the baseline is served (served_by_rule = baseline).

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

| target   |   horizon | model       | stated   |     n |   mean_stated |   observed |
|:---------|----------:|:------------|:---------|------:|--------------:|-----------:|
| price    |         1 | persistence | 20%-40%  | 47375 |         0.265 |      0.625 |
| price    |         3 | persistence | 0%-20%   | 46768 |         0.133 |      0.33  |
| price    |         7 | persistence | 0%-20%   | 46397 |         0.097 |      0.206 |
| price    |        15 | lightgbm    | 0%-20%   |  7541 |         0.092 |      0.181 |
| price    |        15 | lightgbm    | 20%-40%  |   806 |         0.263 |      0.161 |
| price    |        15 | lightgbm    | 40%-60%  | 15767 |         0.546 |      0.486 |
| price    |        15 | lightgbm    | 60%-80%  | 15632 |         0.68  |      0.613 |
| price    |        15 | lightgbm    | 80%-100% |  6155 |         0.905 |      0.714 |
| price    |        30 | lightgbm    | 0%-20%   |  5267 |         0.079 |      0.105 |
| price    |        30 | lightgbm    | 20%-40%  |   213 |         0.248 |      0.014 |
| price    |        30 | lightgbm    | 40%-60%  | 15122 |         0.548 |      0.51  |
| price    |        30 | lightgbm    | 60%-80%  | 15767 |         0.681 |      0.649 |
| price    |        30 | lightgbm    | 80%-100% |  8526 |         0.926 |      0.759 |
| price    |        60 | ensemble    | 0%-20%   |  3747 |         0.056 |      0.08  |
| price    |        60 | ensemble    | 20%-40%  |    10 |         0.258 |      0.2   |
| price    |        60 | ensemble    | 40%-60%  | 12283 |         0.547 |      0.532 |
| price    |        60 | ensemble    | 60%-80%  | 15990 |         0.693 |      0.706 |
| price    |        60 | ensemble    | 80%-100% | 10889 |         0.917 |      0.797 |
| price    |        90 | xgboost     | 0%-20%   |  1770 |         0.052 |      0.053 |
| price    |        90 | xgboost     | 20%-40%  |     5 |         0.24  |      0     |
| price    |        90 | xgboost     | 40%-60%  |  8863 |         0.551 |      0.683 |
| price    |        90 | xgboost     | 60%-80%  | 18788 |         0.696 |      0.722 |
| price    |        90 | xgboost     | 80%-100% | 11791 |         0.913 |      0.864 |
