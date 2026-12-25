# Phase 5 Report: Mobile app + web admin

Status: built, type-checked, unit-tested, and checked visually in a phone-sized browser. A demo version (no server)
is available as an artifact: real MSAMB prices for 14–19 Dec 2026, sample forecasts, labelled on every screen.

## Mobile app (`mobile/`, Expo SDK 58 · React Native 0.88 · Expo Router)
| Screen | What it does |
|---|---|
| Onboarding | Language (Marathi first) → role (farmer, trader, exporter, FPO) → markets (search in English or Marathi) |
| Login | Phone + 6-digit SMS code; consent tick required for new accounts (DPDP) |
| Home | One card per market: latest price and change, arrivals, 7/14/28-day forecast, trend with confidence, low-confidence warning, alert, **Listen** (reads it aloud in mr/hi/en) |
| Market detail | Price line + arrival bars for 1 month / 1 year / 10 years (yellow bar = main yard didn't report), forecast fan chart (P10–P90 band), drivers with % impact, plain-language summary |
| Sell / Hold | Quantity, storage loss %/week, transport cost per market → best market and day within 28 days, extra ₹ vs selling now, range for each option |
| Alerts · Settings | Alert history; language, 7 AM message time, channels, push registration, download my data, delete account |

Design for low-literacy, sunlight and cheap phones: 18 px+ text, 56 px buttons, high contrast, trend always shown as
arrow + word + colour (never colour alone), sample data and low confidence always labelled.

Offline: every GET is cached with its ETag. On a weak network an unchanged answer costs ~100 bytes (304); with no
network the saved copy is shown with "Offline – showing saved data from …".

Checks: strict TypeScript, no errors · 19 Jest tests (all strings present in all 3 languages with the same placeholders,
Indian digit grouping, chart maths with gaps for missing days, offline cache behaviour, demo maths matching the server).

Fixed during the visual check: English market names in the Marathi advisor (the API now sends translated names with each
subscription), a cut-off tab label, missing chart dates, arrival bars spilling past the chart edge.

## Admin dashboard (`admin/`, Next.js 16, static export)
Data-source health, market-name review queue, policy-event review (approve / correct the date or value / reject),
model versions, notification delivery, commodity on/off. Tested against the live API with the real snapshot:
MSAMB shows "ok, 120 loaded, 2 rejected"; resolving a queued market name cleared the queue; the two unconfirmed
2019/2020 bans wait for review, flagged "no source".

## Backend additions this phase
- `POST /v1/advisor`: best mandi and day: expected price × (1 − storage loss) − transport, P10/P50/P90, extra vs selling now.
- Admin: resolve market aliases, review policy events (curated seed events protected), commodity on/off.
- CORS allow-list (`CORS_ORIGINS`) for the dashboard and Expo web. Subscriptions include translated market names.
Backend total: 85 tests passing.

## To ship to phones (your side)
1. An Expo account; then `npx eas-cli@latest build -p android` for an APK/AAB (Play Console account for the store).
2. Firebase project with the Android app added (`google-services.json`), and for iOS an APNs key.
3. Host the API over HTTPS, set `EXPO_PUBLIC_API_URL` and `CORS_ORIGINS`.
4. Play Store listing needs a privacy policy URL, the same notice as `CONSENT_VERSION`.
