# Backtest report

> ⚠️ **SYNTHETIC DATA.** These numbers come from generated test data with known, made-up effects. They show that the pipeline works. They say **nothing** about real forecast accuracy.

Generated 2026-12-20 15:06 UTC · origins 2024-01-01 → 2026-09-01 every 120 days · horizons [1, 7, 14, 28] days · 3 market groups

## Champion per target and horizon

| target | horizon | champion | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|
| arrival | 1 | lightgbm | 70.2 | 81% | 53% |
| arrival | 7 | lightgbm | 75.6 | 79% | 55% |
| arrival | 14 | lightgbm | 77.6 | 81% | 61% |
| arrival | 28 | lightgbm | 84.4 | 80% | 70% |
| price | 1 | persistence | 11.4 | 80% | 76% |
| price | 7 | persistence | 33.0 | 80% | 32% |
| price | 14 | lightgbm | 44.4 | 81% | 48% |
| price | 28 | lightgbm | 64.0 | 81% | 57% |

## LightGBM skill vs 'tomorrow = today' (pinball loss, higher is better)

| target | horizon | pinball_skill_% |
|---|---|---|
| arrival | 1 | +15.8% |
| arrival | 7 | +16.5% |
| arrival | 14 | +20.5% |
| arrival | 28 | +28.6% |
| price | 1 | +0.3% |
| price | 7 | +1.4% |
| price | 14 | +8.0% |
| price | 28 | +12.6% |

## All models

| target | horizon | model | n | MAPE | sMAPE | pinball | coverage_80 | direction_acc |
|---|---|---|---|---|---|---|---|---|
| arrival | 1 | lightgbm | 3,240 | 13.4 | 13.3 | 70.2 | 81% | 53% |
| arrival | 1 | persistence | 3,240 | 15.5 | 16.2 | 83.3 | 80% | 12% |
| arrival | 1 | seasonal_naive | 3,240 | 21.7 | 20.9 | 110.8 | 80% | 45% |
| arrival | 7 | lightgbm | 3,231 | 14.5 | 14.3 | 75.6 | 79% | 55% |
| arrival | 7 | persistence | 3,231 | 16.6 | 17.3 | 90.5 | 79% | 11% |
| arrival | 7 | seasonal_naive | 3,231 | 23.2 | 22.1 | 118.5 | 78% | 47% |
| arrival | 14 | lightgbm | 3,210 | 15.1 | 14.8 | 77.6 | 81% | 61% |
| arrival | 14 | persistence | 3,210 | 18.2 | 18.7 | 97.5 | 79% | 11% |
| arrival | 14 | seasonal_naive | 3,210 | 23.6 | 22.5 | 118.4 | 79% | 50% |
| arrival | 28 | lightgbm | 3,168 | 16.7 | 16.3 | 84.4 | 80% | 70% |
| arrival | 28 | persistence | 3,168 | 22.8 | 22.9 | 118.1 | 79% | 8% |
| arrival | 28 | seasonal_naive | 3,168 | 25.4 | 24.1 | 126.7 | 79% | 61% |
| price | 1 | lightgbm | 3,240 | 2.0 | 2.0 | 11.4 | 80% | 76% |
| price | 1 | persistence | 3,240 | 2.0 | 2.0 | 11.4 | 80% | 76% |
| price | 1 | seasonal_naive | 3,240 | 2.9 | 2.9 | 16.6 | 80% | 61% |
| price | 7 | lightgbm | 3,231 | 6.0 | 6.0 | 32.5 | 79% | 41% |
| price | 7 | persistence | 3,231 | 5.8 | 5.8 | 33.0 | 80% | 32% |
| price | 7 | seasonal_naive | 3,231 | 8.2 | 8.2 | 46.3 | 78% | 35% |
| price | 14 | lightgbm | 3,210 | 8.2 | 8.1 | 44.4 | 81% | 48% |
| price | 14 | persistence | 3,210 | 8.5 | 8.5 | 48.3 | 80% | 22% |
| price | 14 | seasonal_naive | 3,210 | 11.5 | 11.5 | 64.1 | 78% | 39% |
| price | 28 | lightgbm | 3,168 | 11.7 | 11.5 | 64.0 | 81% | 57% |
| price | 28 | persistence | 3,168 | 12.9 | 12.9 | 73.2 | 77% | 16% |
| price | 28 | seasonal_naive | 3,168 | 15.9 | 15.7 | 89.9 | 79% | 47% |

Metric guide: MAPE/sMAPE = typical % error of the P50; pinball = quality of the whole P10–P90 range (lower is better); coverage_80 = how often the actual fell inside P10–P90 (target ≈ 80%); direction_acc = Up/Down/Stable (±3%) called correctly.
