# Deployment runbook

One Linux server runs everything with `docker-compose.prod.yml`. Phones talk to the API over HTTPS; the admin
dashboard is static files served by the same Caddy proxy.

## 1. What you need
| Item | Notes |
|---|---|
| Server | 4 vCPU, 8 GB RAM, 100 GB SSD, Ubuntu 24.04, Docker + compose plugin. Host it in India (DPDP Act). |
| Domains | `api.<yours>` and `admin.<yours>` pointing (A record) at the server. Ports 80 and 443 open. |
| Secrets | `openssl rand -hex 32` three times: `JWT_SECRET`, `PHONE_PEPPER`, `PHONE_ENC_KEY`. Keep a copy offline: losing `PHONE_ENC_KEY` makes stored phone numbers unreadable. |
| Data keys | `DATA_GOV_IN_API_KEY` (free, data.gov.in) for the 10-year backfill. `COMTRADE_API_KEY` optional. |
| Messaging | Firebase service-account JSON (`FCM_CREDENTIALS_JSON`); SMS needs DLT-registered sender + templates (Twilio or an Indian provider). |

## 2. First start
```bash
git clone <repo> agri-mind && cd agri-mind
cp .env.example .env        # fill in: ENV values below, secrets, domains, CORS_ORIGINS=https://admin.<yours>
#   ALLOW_SYNTHETIC_DATA=false   NOTIFY_CHANNEL_PUSH=fcm   POSTGRES_PASSWORD=<random>
(cd admin && npm ci && NEXT_PUBLIC_API_URL=https://api.<yours> npm run build)
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs -f migrate api   # migrate exits 0, api reports healthy
```
The API refuses to start in production with dev secrets, synthetic data allowed, console push, or a localhost CORS
origin (`Settings.validate_for_prod`).

Then load reference data and history (one time, ~1–3 hours, mostly the backfill):
```bash
C="docker compose -f docker-compose.prod.yml exec api"
$C python -m app.pipeline.flows seed
$C python -m app.pipeline.flows seed-phase2
$C python -m app.pipeline.flows weather-archive --start 2015-01-01 --end $(date +%F)
for crop in onion tomato potato garlic; do                # every district in data/seed/datagovin_districts.csv
  $C python -m app.pipeline.flows datagovin-backfill --commodity $crop --priority   # resumable: re-run if interrupted
done
$C python -m app.pipeline.flows comtrade --start 2019-01 --end $(date -d '-2 month' +%Y-%m)
$C python -m app.pipeline.flows exports
```
Make yourself admin: log in once in the app, then
`docker compose -f docker-compose.prod.yml exec db psql -U agrimind -c "UPDATE app.users SET role='ADMIN' WHERE id='<your id from /v1/me>'"`.
In the dashboard, review the market-name queue and the two unconfirmed 2019/2020 policy events before training.

Train and check, per crop, before switching it on for users:
```bash
$C python -m app.ml.cli backtest --commodity tomato        # read reports/backtest_real_tomato.md
$C python -m app.ml.cli train-forecast --commodity tomato --to-db
```
`train-forecast --to-db` refuses crops with less than 3 years of prices, so nothing is published from thin data.

## 3. Daily schedule (jobs container, Asia/Kolkata)
`python -m app.jobs --list` prints it. In short: 21:15 MSAMB prices (all active crops) · 05:15 weather forecast ·
05:25 yesterday's weather · 05:40 features per crop · 06:00 forecasts per crop · 06:30 alerts · 06:35 plan briefs ·
every 5 min the notify container sends what is due (briefs at each user's 07:00, quiet hours respected) ·
day 5 of each month: Comtrade + export summaries. Run one job by hand: `$C python -m app.jobs --run forecast:onion`.

## 4. Backups and restore
The `backup` container writes `agrimind_YYYY-MM-DD.dump` at 02:30 IST and keeps 14 days in the `backups` volume.
Copy them off the server daily (e.g. `rclone` to object storage in India). Test a restore monthly:
```bash
docker compose -f docker-compose.prod.yml exec -T db createdb -U agrimind restore_test
docker compose -f docker-compose.prod.yml exec -T db pg_restore -U agrimind -d restore_test /backups/agrimind_<date>.dump
```
(mount the backups volume into `db` for this, or `docker cp` the file in.)

## 5. Updating
```bash
git pull && (cd admin && npm ci && npm run build)
docker compose -f docker-compose.prod.yml up -d --build      # migrate runs pending db/migrations/*.sql first
```
Migrations are tracked in `app.schema_migrations`; `python -m app.core.migrate --status` lists them. A database
created by the dev compose (Docker initdb) is recognised and its existing files recorded, not re-run.

## 6. Watching it
- `GET https://api.<yours>/health` every minute from an uptime checker.
- Dashboard → Data sources: anything "stale" (no run for 36 h) or "failed" needs a look.
- Dashboard → Notifications: delivery rate per channel; dead push tokens are removed automatically.
- Logs: `docker compose -f docker-compose.prod.yml logs --since 24h jobs`.

## 7. Phone app release
```bash
cd mobile && npm ci
# set the real API URL in eas.json (production.env.EXPO_PUBLIC_API_URL) and your own package id in app.json
npx eas-cli@latest login && npx eas-cli@latest build -p android --profile production
npx eas-cli@latest submit -p android --profile production      # Play Console internal track first
```
Play Store needs: a privacy policy URL (same text as the in-app consent, `CONSENT_VERSION`), the data-safety form
(phone number, language, markets; nothing sold or shared), and the content rating. Add `google-services.json`
from Firebase for push. iOS: an Apple developer account and an APNs key in Firebase.
