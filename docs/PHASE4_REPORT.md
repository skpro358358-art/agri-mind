# Phase 4 Report: API, login, 7 AM brief, alerts

Status: built and tested end to end on real Postgres (83 tests in total). Prices in the tests are the real MSAMB snapshot;
forecasts are inserted as labelled synthetic until the models run on real history.

## API (FastAPI, `/docs` gives interactive documentation)
| Endpoint | Purpose |
|---|---|
| `POST /v1/auth/otp/request` · `POST /v1/auth/otp/verify` | Phone login with a 6-digit SMS code. New accounts must accept the current privacy notice (`consent_version`) |
| `GET /v1/commodities` · `GET /v1/markets?q=&state=&tier=` | Lists. Search works in English or Marathi ("लासलगाव"). Sub-yards roll into their APMC |
| `GET /v1/markets/{id}/prices?range=1M\|1Y\|10Y` | Price + arrival history, daily / weekly / monthly, main yard + sub-yards, `is_synthetic` flag |
| `GET /v1/markets/{id}/forecast?lang=mr` | Latest P10/P50/P90 for 1/7/14/28 days, direction + confidence, drivers, summary in the user's language, disclaimer |
| `GET/PATCH /v1/me` · `PUT /v1/me/subscriptions` · `GET/PUT /v1/me/notification-prefs` | Profile (language, role, state/district, timezone), markets, brief time, quiet hours, channels |
| `POST/DELETE /v1/me/alert-rules` · `GET /v1/me/alerts` | Price above/below and % change thresholds. Alert history |
| `POST /v1/me/devices` · `GET /v1/me/brief` | Register a phone for push. Preview today's brief |
| `GET /v1/me/export` · `DELETE /v1/me` | DPDP rights: download all personal data; erase the account immediately |
| `GET /v1/admin/source-health` · `alias-queue` · `models` · `notifications` | Admin only: data freshness per source, unmatched market names, model versions, delivery stats |

Low-bandwidth features: gzip, ETags (an unchanged reply costs about 100 bytes: a "304 Not Modified"), 5-minute cache headers.
Rate limits: 240 requests/min per IP; OTP: 3 codes per phone per 15 min, 10 per IP per hour, 5 tries per code.

## Security & privacy
- Phone numbers: stored **encrypted** (pgcrypto) and looked up by a keyed hash. Decrypted only to send an SMS or for the user's own export.
- OTP codes: stored only as a keyed hash; expire after 5 minutes.
- Login tokens: signed JWT, 30 days. The ADMIN role can never be self-assigned at signup.
- Production refuses to start with default secrets or console notifications (`validate_for_prod`).

## The 7 AM brief (exact format from the brief, in 3 languages)
```
ॲग्री माइंड | कांदा – लासलगाव | 20 डिसेंबर
ताजा (19 डिसेंबर): ₹1,928/क्विंटल (-4.4%) | आवक: 24,712 क्विंटल
अंदाज: 7 दिवस ₹2,050 | 14 दिवस ₹2,100 | 28 दिवस ₹2,200 (कल: वाढ, खात्री 72%)
मुख्य कारणे: आवक (+4%), उत्पादन भागातील पाऊस व हवामान (+2%)
सूचना: उत्पादन भागात मुसळधार पावसाचा अंदाज (300 मिमी, पुढील 7 दिवस)
संकेत: थांबणे फायद्याचे ठरू शकते (दर वाढण्याचा अंदाज) (फक्त माहिती, सल्ला नाही)
⚠ नमुना माहिती, खरे दर नाहीत
```
(Line 1–2 are real MSAMB numbers. Forecast lines and the rain are test data, hence the last line.)
- "Today" becomes "Latest (19 Dec)" when the newest report is older than today (mandis report in the evening).
- The **sell/hold signal** shows only when the 14- or 28-day forecast moves ≥ 5% with ≥ 60% confidence. Otherwise
  it says "no strong signal". It's always marked "info only, not advice".
- Low confidence, missing forecasts and sample data are always written out in the brief.
- Push gets the full brief; SMS/WhatsApp get a short version (≤ 480 characters).

## Alerts
User thresholds (price above/below, % change) plus automatic ones for every subscriber: arrival surge (≥ 1.5× the
4-week average), forecast heavy rain (≥ 64.5 mm/day) or heat (≥ 40 °C) in the growing area, and reviewed export or
buffer-stock policy changes. Each fires at most once per user, market and day. During quiet hours an alert
waits until they end.

## Scheduling & delivery
- **06:30 IST:** evaluate alerts, queue today's briefs at each user's own 07:00 (timezone-aware).
- **Every 5 min:** send what's due. Rows are claimed with `SKIP LOCKED` (safe with several workers).
  Failures retry after 5 and then 10 minutes, then the row is marked failed. Dead push tokens are removed.
- Channels: Firebase push (FCM HTTP v1), Twilio SMS and WhatsApp, and a console sender for development.

## Before real sends (your side)
1. **Firebase project:** create one, add the Android/iOS apps, and put the service-account JSON in `FCM_CREDENTIALS_JSON`.
2. **SMS in India:** register on a DLT platform (sender ID + OTP and brief templates) before any SMS provider will deliver.
3. **WhatsApp (optional):** a Business account with approved templates for the brief.
4. **Privacy notice:** write the notice that `CONSENT_VERSION` refers to (what's collected, why, retention, contact),
   ideally reviewed by a lawyer for DPDP compliance.
