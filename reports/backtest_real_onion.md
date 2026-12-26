# Backtest report


Generated 2026-12-26 09:28 UTC · origins 2024-01-01 → 2026-09-01 every 120 days · horizons [30, 60, 90] days · 58 market groups

## Champion per target and horizon

| target | horizon | champion | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|
| price | 1 | lightgbm | 40.7 | 85% | 63% |
| price | 3 | persistence | 73.4 | 81% | 33% |
| price | 7 | xgboost | 92.7 | 81% | 45% |
| price | 15 | xgboost | 110.5 | 81% | 51% |
| price | 30 | lightgbm | 150.4 | 77% | 57% |
| price | 60 | xgboost | 202.0 | 71% | 62% |
| price | 90 | lightgbm | 227.2 | 75% | 68% |

## LightGBM skill vs 'tomorrow = today' (pinball loss, higher is better)

| target | horizon | pinball_skill_% |
|---|---|---|
| price | 1 | +9.9% |
| price | 3 | -4.3% |
| price | 7 | +0.4% |
| price | 15 | +5.5% |
| price | 30 | +8.9% |
| price | 60 | +4.4% |
| price | 90 | +21.0% |

## All models

| target | horizon | model | n | MAPE | sMAPE | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|---|---|---|
| price | 1 | catboost | 47,375 | 7.2 | 6.5 | 42.8 | 82% | 62% |
| price | 1 | ensemble | 47,375 | 7.0 | 6.3 | 40.7 | 82% | 63% |
| price | 1 | lightgbm | 47,375 | 6.9 | 6.2 | 40.7 | 85% | 63% |
| price | 1 | persistence | 47,375 | 6.9 | 6.1 | 45.2 | 80% | 63% |
| price | 1 | seasonal_naive | 47,375 | 11.1 | 9.7 | 75.3 | 80% | 56% |
| price | 1 | xgboost | 47,375 | 6.9 | 6.2 | 41.0 | 81% | 63% |
| price | 3 | catboost | 46,768 | 16.0 | 13.8 | 85.2 | 75% | 40% |
| price | 3 | ensemble | 46,768 | 14.2 | 12.4 | 74.5 | 79% | 41% |
| price | 3 | lightgbm | 46,768 | 14.3 | 12.5 | 76.5 | 80% | 41% |
| price | 3 | persistence | 46,768 | 12.6 | 11.4 | 73.4 | 81% | 33% |
| price | 3 | seasonal_naive | 46,768 | 19.3 | 16.7 | 118.2 | 80% | 37% |
| price | 3 | xgboost | 46,768 | 13.5 | 12.0 | 72.1 | 81% | 40% |
| price | 7 | catboost | 46,372 | 20.1 | 17.2 | 109.3 | 78% | 45% |
| price | 7 | ensemble | 46,372 | 17.9 | 15.7 | 93.6 | 81% | 46% |
| price | 7 | lightgbm | 46,372 | 18.2 | 15.9 | 94.9 | 82% | 46% |
| price | 7 | persistence | 46,372 | 17.0 | 15.4 | 95.3 | 81% | 21% |
| price | 7 | seasonal_naive | 46,372 | 25.6 | 21.8 | 151.1 | 81% | 37% |
| price | 7 | xgboost | 46,372 | 17.5 | 15.6 | 92.7 | 81% | 45% |
| price | 15 | catboost | 45,821 | 24.7 | 21.0 | 130.1 | 78% | 52% |
| price | 15 | ensemble | 45,821 | 21.7 | 19.2 | 112.1 | 81% | 52% |
| price | 15 | lightgbm | 45,821 | 22.8 | 19.9 | 114.5 | 83% | 52% |
| price | 15 | persistence | 45,821 | 21.6 | 19.7 | 121.2 | 82% | 15% |
| price | 15 | seasonal_naive | 45,821 | 31.0 | 26.3 | 185.6 | 83% | 41% |
| price | 15 | xgboost | 45,821 | 20.7 | 19.0 | 110.5 | 81% | 51% |
| price | 30 | catboost | 44,815 | 28.2 | 25.8 | 161.3 | 74% | 57% |
| price | 30 | ensemble | 44,815 | 26.1 | 24.0 | 147.8 | 76% | 58% |
| price | 30 | lightgbm | 44,815 | 27.1 | 24.9 | 150.4 | 77% | 57% |
| price | 30 | persistence | 44,815 | 28.7 | 26.4 | 165.1 | 84% | 10% |
| price | 30 | seasonal_naive | 44,815 | 38.9 | 33.0 | 233.4 | 85% | 45% |
| price | 30 | xgboost | 44,815 | 25.6 | 23.7 | 148.8 | 75% | 56% |
| price | 60 | catboost | 42,843 | 34.1 | 33.6 | 211.6 | 69% | 61% |
| price | 60 | ensemble | 42,843 | 31.9 | 31.6 | 201.8 | 68% | 61% |
| price | 60 | lightgbm | 42,843 | 34.1 | 33.2 | 213.1 | 67% | 59% |
| price | 60 | persistence | 42,843 | 39.4 | 36.3 | 222.8 | 85% | 6% |
| price | 60 | seasonal_naive | 42,843 | 53.8 | 43.8 | 314.1 | 89% | 49% |
| price | 60 | xgboost | 42,843 | 31.3 | 31.0 | 202.0 | 71% | 62% |
| price | 90 | catboost | 41,141 | 35.4 | 37.6 | 270.4 | 70% | 64% |
| price | 90 | ensemble | 41,141 | 35.4 | 35.8 | 237.4 | 73% | 68% |
| price | 90 | lightgbm | 41,141 | 36.1 | 36.2 | 227.2 | 75% | 68% |
| price | 90 | persistence | 41,141 | 50.1 | 46.1 | 287.7 | 87% | 4% |
| price | 90 | seasonal_naive | 41,141 | 72.1 | 53.3 | 389.1 | 88% | 51% |
| price | 90 | xgboost | 41,141 | 38.0 | 36.3 | 227.0 | 74% | 72% |

Metric guide: MAPE/sMAPE = typical % error of the P50; pinball = quality of the whole P10–P90 range (lower is better); coverage_80 = how often the actual fell inside P10–P90 (target ≈ 80%); direction_acc = Up/Down/Stable (±3%) called correctly.

## Direction confidence: stated vs what happened

Confidence shown in the app is the observed rate (isotonic fit per horizon), not the stated one.

| target   |   horizon | model       | stated   |     n |   mean_stated |   observed |
|:---------|----------:|:------------|:---------|------:|--------------:|-----------:|
| price    |         1 | lightgbm    | 0%-20%   | 12375 |         0.156 |      0.376 |
| price    |         1 | lightgbm    | 20%-40%  | 18084 |         0.28  |      0.576 |
| price    |         1 | lightgbm    | 40%-60%  |  6934 |         0.498 |      0.769 |
| price    |         1 | lightgbm    | 60%-80%  |  5288 |         0.683 |      0.913 |
| price    |         1 | lightgbm    | 80%-100% |  4694 |         0.949 |      0.98  |
| price    |         3 | persistence | 0%-20%   | 46768 |         0.133 |      0.33  |
| price    |         7 | xgboost     | 0%-20%   | 10824 |         0.117 |      0.218 |
| price    |         7 | xgboost     | 20%-40%  |  1097 |         0.251 |      0.312 |
| price    |         7 | xgboost     | 40%-60%  | 18452 |         0.546 |      0.476 |
| price    |         7 | xgboost     | 60%-80%  | 14794 |         0.679 |      0.579 |
| price    |         7 | xgboost     | 80%-100% |  1205 |         0.846 |      0.812 |
| price    |        15 | xgboost     | 0%-20%   |  6831 |         0.094 |      0.162 |
| price    |        15 | xgboost     | 20%-40%  |    84 |         0.222 |      0.238 |
| price    |        15 | xgboost     | 40%-60%  | 16554 |         0.55  |      0.49  |
| price    |        15 | xgboost     | 60%-80%  | 18510 |         0.677 |      0.589 |
| price    |        15 | xgboost     | 80%-100% |  3842 |         0.889 |      0.842 |
| price    |        30 | lightgbm    | 0%-20%   |  3664 |         0.074 |      0.075 |
| price    |        30 | lightgbm    | 20%-40%  |   249 |         0.264 |      0.116 |
| price    |        30 | lightgbm    | 40%-60%  | 13559 |         0.551 |      0.511 |
| price    |        30 | lightgbm    | 60%-80%  | 19057 |         0.684 |      0.598 |
| price    |        30 | lightgbm    | 80%-100% |  8286 |         0.911 |      0.844 |
| price    |        60 | xgboost     | 0%-20%   |  3292 |         0.054 |      0.043 |
| price    |        60 | xgboost     | 40%-60%  | 12238 |         0.548 |      0.504 |
| price    |        60 | xgboost     | 60%-80%  | 16841 |         0.694 |      0.711 |
| price    |        60 | xgboost     | 80%-100% | 10472 |         0.91  |      0.786 |
| price    |        90 | lightgbm    | 0%-20%   |  1897 |         0.046 |      0.041 |
| price    |        90 | lightgbm    | 20%-40%  |     3 |         0.24  |      0     |
| price    |        90 | lightgbm    | 40%-60%  |  9483 |         0.55  |      0.552 |
| price    |        90 | lightgbm    | 60%-80%  | 18069 |         0.693 |      0.695 |
| price    |        90 | lightgbm    | 80%-100% | 11689 |         0.914 |      0.854 |

## Champions re-selected (26 Dec 2026)

A model now replaces a simpler one only if it is at least 2% better on pinball loss and no worse on WAPE.

| target   |   horizon | champion    |   pinball |   coverage_80 |   direction_acc | calibrated   |
|:---------|----------:|:------------|----------:|--------------:|----------------:|:-------------|
| price    |         1 | persistence |   45.1579 |       79.8712 |         62.5034 | True         |
| price    |         3 | persistence |   73.3827 |       81.111  |         33.014  | True         |
| price    |         7 | persistence |   95.3258 |       81.2301 |         20.5684 | True         |
| price    |        15 | xgboost     |  110.538  |       81.0458 |         51.0334 | True         |
| price    |        30 | lightgbm    |  150.363  |       77.146  |         57.2152 | True         |
| price    |        60 | xgboost     |  202.027  |       71.2625 |         61.8981 | True         |
| price    |        90 | lightgbm    |  227.196  |       75.3579 |         67.711  | True         |
