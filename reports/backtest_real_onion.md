# Backtest report


Generated 2026-12-21 10:52 UTC · origins 2024-01-01 → 2026-09-01 every 120 days · horizons [1, 7, 14, 28] days · 58 market groups

## Champion per target and horizon

| target | horizon | champion | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|
| price | 1 | lightgbm | 40.7 | 85% | 63% |
| price | 7 | persistence | 95.3 | 81% | 21% |
| price | 14 | lightgbm | 114.2 | 82% | 52% |
| price | 28 | lightgbm | 143.2 | 78% | 58% |

## LightGBM skill vs 'tomorrow = today' (pinball loss, higher is better)

| target | horizon | pinball_skill_% |
|---|---|---|
| price | 1 | +9.9% |
| price | 7 | +0.4% |
| price | 14 | +3.2% |
| price | 28 | +9.8% |

## All models

| target | horizon | model | n | MAPE | sMAPE | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|---|---|---|
| price | 1 | lightgbm | 47,375 | 6.9 | 6.2 | 40.7 | 85% | 63% |
| price | 1 | persistence | 47,375 | 6.9 | 6.1 | 45.2 | 80% | 63% |
| price | 1 | seasonal_naive | 47,375 | 11.1 | 9.7 | 75.3 | 80% | 56% |
| price | 7 | lightgbm | 46,298 | 18.2 | 15.9 | 94.9 | 82% | 46% |
| price | 7 | persistence | 46,298 | 17.0 | 15.4 | 95.3 | 81% | 21% |
| price | 7 | seasonal_naive | 46,298 | 25.6 | 21.8 | 151.2 | 81% | 37% |
| price | 14 | lightgbm | 45,784 | 22.0 | 19.5 | 114.2 | 82% | 52% |
| price | 14 | persistence | 45,784 | 21.1 | 19.1 | 118.0 | 82% | 16% |
| price | 14 | seasonal_naive | 45,784 | 30.3 | 25.8 | 181.7 | 83% | 40% |
| price | 28 | lightgbm | 44,870 | 25.6 | 23.4 | 143.2 | 78% | 58% |
| price | 28 | persistence | 44,870 | 27.6 | 25.5 | 158.7 | 84% | 10% |
| price | 28 | seasonal_naive | 44,870 | 37.7 | 32.1 | 227.7 | 85% | 45% |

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
| price    |         7 | persistence | 0%-20%   | 46298 |         0.097 |      0.206 |
| price    |        14 | lightgbm    | 0%-20%   |  5500 |         0.086 |      0.157 |
| price    |        14 | lightgbm    | 20%-40%  |   352 |         0.257 |      0.216 |
| price    |        14 | lightgbm    | 40%-60%  | 15543 |         0.549 |      0.485 |
| price    |        14 | lightgbm    | 60%-80%  | 19013 |         0.68  |      0.578 |
| price    |        14 | lightgbm    | 80%-100% |  5376 |         0.883 |      0.773 |
| price    |        28 | lightgbm    | 0%-20%   |  4205 |         0.073 |      0.094 |
| price    |        28 | lightgbm    | 20%-40%  |   181 |         0.277 |      0.149 |
| price    |        28 | lightgbm    | 40%-60%  | 13951 |         0.549 |      0.515 |
| price    |        28 | lightgbm    | 60%-80%  | 19283 |         0.681 |      0.64  |
| price    |        28 | lightgbm    | 80%-100% |  7250 |         0.915 |      0.825 |
