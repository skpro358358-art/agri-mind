# Agri Mind website on GitHub (no server, laptop can be off)

Every day at 22:15 and 06:00 (India time) GitHub runs `.github/workflows/daily-site.yml`. Each run:
1. restores the database saved by the last run (the repo's **state** release; the first run uses
   `data/bootstrap/agrimind-public.dump`);
2. runs the laptop's daily jobs (`python -m app.cloud_daily`): MSAMB prices for the last 8 days, weather,
   scoring of past forecasts, features and forecasts per crop, the backtest on Sundays and trade data on the 5th;
3. writes every screen's data as JSON files (`python -m app.static_site`);
4. builds the website with `EXPO_PUBLIC_API_URL=static`, so the app reads those files and does market search and
   the sell/hold advisor in the browser;
5. publishes it on GitHub Pages (`https://<user>.github.io/<repo>/`) and saves the database for the next run.

If a download fails (for example the market board's site is down), the run still publishes what the database has,
and the run's page on GitHub shows a yellow warning naming the step. If the whole run fails, the previous website
stays up.

**No personal data is published:** the saved database excludes every account table (users, subscriptions, alerts,
devices, login codes). The website has no login; accounts, alerts and the 7 AM message need the laptop or a server.

## One-time setup
1. Create a **public** repository and push this code to it.
2. Repository **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Actions → Daily website → Run workflow**. About 10 minutes later the site is at the address shown on the run.

Optional: a free UN Comtrade key as the repository secret `COMTRADE_API_KEY` (Settings → Secrets and variables →
Actions) raises the trade-data limits. The data.gov.in key is not needed for the daily run.
