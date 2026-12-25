-- Who uses Agri Mind: profile asked at sign-up, activity for follow-up, and a separate opt-in for update messages.
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS taluka TEXT;
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS village TEXT;
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ;      -- any signed-in request, at most hourly
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS app_version TEXT;             -- from the X-App-Version header
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS app_platform TEXT;            -- android | ios | web
-- Consent for news / new-feature messages is separate from consent to use the app (DPDP Act 2023; TRAI for promotional SMS)
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS updates_opt_in BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE app.users ADD COLUMN IF NOT EXISTS updates_opt_in_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS users_district ON app.users (district_id);
CREATE INDEX IF NOT EXISTS users_last_seen ON app.users (last_seen_at DESC);
