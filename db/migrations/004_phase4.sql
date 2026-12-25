-- Phase 4: OTP login, alert de-duplication, notification retries.
CREATE TABLE app.otp_codes (
    id           BIGSERIAL PRIMARY KEY,
    phone_hash   CHAR(64) NOT NULL,
    code_hash    CHAR(64) NOT NULL,          -- HMAC of the code; the code itself is never stored
    expires_at   TIMESTAMPTZ NOT NULL,
    attempts     SMALLINT NOT NULL DEFAULT 0,
    consumed_at  TIMESTAMPTZ,
    request_ip   TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX otp_codes_phone_time ON app.otp_codes (phone_hash, created_at DESC);

CREATE TABLE app.alert_events (
    id           BIGSERIAL PRIMARY KEY,
    user_id      UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    market_id    INTEGER REFERENCES ref.markets(id),
    rule_key     TEXT NOT NULL,              -- e.g. PRICE_ABOVE:<rule id>, POLICY:<event id>, WEATHER:HEAVY_RAIN
    event_date   DATE NOT NULL,
    severity     TEXT NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO','WARN','CRITICAL')),
    payload      JSONB NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, market_id, rule_key, event_date)
);

ALTER TABLE app.notifications ADD COLUMN attempts SMALLINT NOT NULL DEFAULT 0;
ALTER TABLE app.notifications ADD COLUMN dedup_key TEXT UNIQUE;
ALTER TABLE app.users ADD COLUMN last_login_at TIMESTAMPTZ;
