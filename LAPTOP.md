# Running Agri Mind on this laptop

A stop-gap until there's a server: the same API, daily jobs and backups as production, without the public
web server. Nothing is reachable from outside the laptop.

## One-time setup
1. Install **Docker Desktop** (https://www.docker.com/products/docker-desktop/). In its settings, turn on
   "Start Docker Desktop when you sign in". Give it at least 4 GB of memory (Settings > Resources) if asked.
2. Start Docker Desktop and wait until it says **Engine running**.
3. Double-click **`start-agrimind.cmd`** in this folder.
   The first run builds the app (several minutes) and restores the database from `laptop-data\agrimind.dump`:
   prices 2001 to 21 Dec 2026, weather, exports and the 21 Dec forecasts. Later runs take seconds.
4. Open http://localhost:8000/docs to see the API.

`.env` in this folder holds this laptop's passwords, keys and your data.gov.in key. Keep it private and never
commit it.

## Every day
Nothing to do while the laptop is on and Docker Desktop is running. After a restart, Docker Desktop starts the
services again by itself.

| When (IST) | Job |
|---|---|
| 21:15 | MSAMB prices and arrivals (last ~8 days) |
| 05:15–05:40 | Weather forecast and yesterday's weather, features |
| 05:50 | Score forecasts whose date has passed |
| 06:00 | New forecasts (2 min) |
| 06:30 | Alerts and morning briefs (console only on this laptop: nothing is sent) |
| Sundays 01:30 | Weekly backtest (~15–25 min) |
| 02:30 | Database backup to `laptop-data\backups` (14 days kept) |

**If the laptop was off or asleep**, missed jobs run as soon as it's back, in order. MSAMB keeps 8 days, so a
missed evening is filled the next time. A backup only happens if the laptop is awake at 02:30.

To keep it awake: Settings > System > Power > Screen and sleep, set "When plugged in, put my device to sleep
after" to **Never**.

## The website
Agri Mind is a website while the laptop runs it:
- **On this laptop:** double-click **`open-agrimind.cmd`** (http://localhost:8081).
- **For anyone, anywhere:** double-click **`show-phone-address.cmd`**. It shows (and copies) the public address,
  `https://<random>.trycloudflare.com`. Send that link; it opens on any phone or computer.

Everyone creates an account with their **email ID and a password** (at least 8 characters), then gives their name,
district, taluka and village (asked once). No SMS or email is sent, so it costs nothing. Passwords are stored only in
scrambled form (scrypt); nobody, including you, can read them.
- **Forgot password:** there's no automatic reset (that would need an email service). Double-click
  **`reset-password.cmd`**, type the user's email ID, and give them the temporary password it prints, by phone or
  in person. They can change it in the app: Settings, Change password.
- 10 wrong passwords for one email in 15 minutes blocks that email for 15 minutes, to stop guessing.

## Users and sign-up data
- **`export-users.cmd`** saves everyone who signed up to `reports\users.csv` (opens in Excel, Marathi names
  included) and shows a summary: total users, active in the last 7 and 30 days, by district and role.
  Columns: email, name, role, language, state, district, taluka, village, markets, update opt-in, sign-up date,
  last login, last active, app version and platform. **The file has email IDs: keep it private.**
- **Only message people with `updates_opt_in = True`** about news and new features: that's the separate, optional
  tick on the profile screen. Everyone else agreed only to prices and alerts.
- **`make-me-admin.cmd`** gives your own account admin rights, so the admin API (`/v1/admin/users`) works for you.
  Create your account in the app first.

The address changes whenever the tunnel restarts (laptop or Docker restart): send the new one. A permanent address
needs a domain (see docs/DEPLOYMENT.md).

## Android app (works anywhere, also on mobile data)
The `tunnel` service gives the laptop's API a public **https** address (`https://<random>.trycloudflare.com`)
through Cloudflare, with no account. Only the API goes through it. The address **changes when the tunnel
restarts** (laptop reboot, Docker restart): the app then can't connect until you enter the new one.

**Build the app once** (needs Node.js LTS from nodejs.org and a free account at expo.dev):
1. Double-click **`build-android.cmd`**. Sign in to Expo when asked, answer **Y** to creating the project and the
   Android keystore. The build runs on Expo's servers (10–30 min on the free plan).
2. Open the link it shows on your phone, download the APK, and allow "Install unknown apps" for your browser when
   Android asks.

**Connect the phone:**
1. Double-click **`show-phone-address.cmd`**: it shows the website address and copies it. Send it to yourself (e.g. WhatsApp).
2. Open Agri Mind on the phone, paste the address, tap **Test and connect**.
3. Choose language, role and markets, then create an account with your email ID and a password (or **Sign in** if you
   already have one).

When the address changes: run `show-phone-address.cmd` again, then in the app go to **Settings > Server address > Change**.

## Useful commands (PowerShell in this folder)
```powershell
docker compose -f docker-compose.laptop.yml ps                 # what's running
docker compose -f docker-compose.laptop.yml logs -f jobs       # daily job log
docker compose -f docker-compose.laptop.yml exec api python -m app.ml.score report --days 30   # track record
docker compose -f docker-compose.laptop.yml exec api python -m app.jobs --run msamb-daily      # run a job now
```
**Stop:** double-click `stop-agrimind.cmd` (data is kept). **Start again:** `start-agrimind.cmd`.

Connect pgAdmin or DBeaver to `localhost:5433`, user `agrimind`, password from `.env` (`POSTGRES_PASSWORD`).

## Moving to a server later
On the laptop (don't use `>` in PowerShell for this: it corrupts binary files):
```powershell
docker compose -f docker-compose.laptop.yml exec db pg_dump -U agrimind -Fc -f /tmp/agrimind.dump agrimind
docker compose -f docker-compose.laptop.yml cp db:/tmp/agrimind.dump .\agrimind.dump
```
Copy that file, `reports\` and `laptop-data\raw\` to the server and follow docs/DEPLOYMENT.md; the live
forecast scores come along in the dump.
