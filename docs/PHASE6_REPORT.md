# Phase 6 Report: more crops, 7 languages, export markets, deployment

## 1. Commodities
`data/seed/commodities.csv` now drives everything (seeding, MSAMB codes, HS codes, advisor defaults). Codes were
read from the live sources on 21 Dec 2026, not guessed:

| Crop | Agmarknet id | MSAMB code | HS | Active | Advisor default |
|---|---|---|---|---|---|
| Onion | 23 | 08035 | 070310 | yes | 1 %/week, up to 28 days |
| Tomato | 65 | 08071 | 070200 | yes | 15 %/week, up to 7 days |
| Potato | 24 | 08007 | 070190 | yes | 1 %/week (cold store), 28 days |
| Garlic | 25 | 08045 | 070320 | yes | 0.5 %/week, 28 days |
| Green chilli | 73 | 10013 | 070960 | off | 15 %/week, 7 days |
| Ginger (green) | 87 | 08002 | 091011 | off | 2 %/week, 28 days |
| Pomegranate | 160 | 07007 | 081090 | off | 5 %/week, 14 days |
| Grapes | 22 | 07008 | 080610 | off | 10 %/week, 7 days |
| Banana | 19 | 07014 | 080390 | off | 15 %/week, 7 days |

Storage-loss defaults are planning assumptions the user can change, not measured values. HS 081090 and 070960
also cover other produce, so trade figures for pomegranate and green chilli are upper bounds (noted in the seed).

- MSAMB tomato, potato and garlic come back in the same format as onion; real samples are in `tests/fixtures/`
  and the existing parser handles them. The crop is taken from the request URL, so rows are never mislabelled.
- The nightly MSAMB run now covers every active crop separately: one crop failing doesn't stop the others.
- Markets new to us (e.g. Ratnagiri, Panvel, Ghoti sell tomato but not onion) go to the review queue, as designed.
- The policy-news classifier recognises the crop (English, Hindi, Marathi words); the alert text names it.
- Advisor never suggests holding tomato, chilli, grapes or banana past 7 days.
- **Found and fixed:** alerts had no crop column, so an onion alert and a tomato alert for the same mandi on the
  same day collided and one was dropped. Alerts now carry the crop; weather alerts stay crop-less and fire once.
- Forecast job refuses to save forecasts for a crop with less than 3 years of history.

## 2. Languages
Gujarati, Kannada, Telugu and Tamil added everywhere: app (all 128 strings), 7 AM brief, alerts, forecast
summaries, advisor note, OTP SMS. Tests check every table has all 7 languages with the same placeholders and that
the new ones are in their own script. The app picks the phone's language on first start.

**These four were drafted by us, not by native-speaker farmers.** Have each reviewed in the field before launching
in Gujarat, Karnataka, Andhra/Telangana or Tamil Nadu. Market names in those languages are not filled yet (the
app shows the English name); add them to `ref.markets.names_i18n` as those markets are added.

## 3. Export markets
- `GET /v1/exports/{crop}/destinations`: top 25 importers over the last 12 months from India's Comtrade data:
  tonnes, US$, share, US$/t, change vs a year earlier, India's current export rules (reviewed policy events),
  the domestic mandi price for the last 7 days, and importer rules. With `EXPORT_FX_USD_INR` set, US$/t is also
  shown as ₹/qtl, with the rate's date.
- `GET /v1/exports/{crop}/countries/{iso3}`: monthly history and a 3-month outlook. The outlook is deliberately
  simple (same month last year × recent growth, band from past year-on-year changes) and only shown with 15+
  months of history.
- Importer rules (bans, duties, quotas, plant-health rules) are added in the dashboard with a required source
  link and only shown after approval.
- App: "Export markets" tab for exporters and FPOs, a link in Settings for everyone; destination detail screen.
- With the one real Comtrade month we hold (June 2025), the order is Sri Lanka, Malaysia, UAE, Nepal…, as in the
  source. Load 2019 onwards (`flows comtrade`) to get the 12-month ranking and outlooks.

## 4. Deployment
`docker-compose.prod.yml`: Postgres/TimescaleDB, Redis, a one-shot migrator, API, daily jobs, notification
sender, nightly backups (14 days), Caddy with automatic HTTPS and security headers; only ports 80/443 are open.
`app.core.migrate` tracks migrations (and recognises a database created by the dev compose). `app.jobs` runs the
daily schedule in IST without Prefect. The API now **refuses to start** in production with dev secrets,
synthetic data allowed, console push or a localhost CORS origin (the check existed but nothing called it).
`mobile/eas.json` has development / preview (APK) / production (AAB) builds. Runbook: `docs/DEPLOYMENT.md`.

Not run here: this workspace has no Docker daemon, so the images were not built and the stack was not started.
The compose file passes `docker compose config`; the first real start should be on a staging server.

## 5. Checks
Backend 111 tests (26 new), ruff clean. App 27 tests, strict TypeScript. Admin type-checks and builds (9 pages).
Visual check of the demo in Tamil (home, tomato) and Gujarati (export markets, country detail): no console errors.
