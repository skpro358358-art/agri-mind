-- Phase 6: more commodities, export-country module.
ALTER TABLE ref.commodities
    ADD COLUMN IF NOT EXISTS msamb_code            TEXT,
    ADD COLUMN IF NOT EXISTS storage_loss_pct_week REAL NOT NULL DEFAULT 1.0,   -- advisor default, user can change it
    ADD COLUMN IF NOT EXISTS max_hold_days         SMALLINT NOT NULL DEFAULT 28, -- advisor never suggests holding longer
    ADD COLUMN IF NOT EXISTS notes                 TEXT;

-- Monthly export summary per destination, rebuilt from ext.trade_flows (see app/exports/summary.py).
CREATE TABLE IF NOT EXISTS ext.export_markets_monthly (
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    partner_iso3     CHAR(3)  NOT NULL REFERENCES ref.countries(iso3),
    period_month     DATE     NOT NULL,
    qty_t            DOUBLE PRECISION,
    value_usd        DOUBLE PRECISION,
    unit_value_usd_t DOUBLE PRECISION,
    share_pct        DOUBLE PRECISION,          -- of India's exports of this commodity that month
    PRIMARY KEY (commodity_id, partner_iso3, period_month)
);

-- Rules that block or change trade with one destination (importer bans, quotas, duties). Reviewed like policy events.
CREATE TABLE IF NOT EXISTS ext.importer_rules (
    id               SERIAL PRIMARY KEY,
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    partner_iso3     CHAR(3)  NOT NULL REFERENCES ref.countries(iso3),
    rule_type        TEXT NOT NULL CHECK (rule_type IN ('IMPORT_BAN','IMPORT_DUTY','QUOTA','PHYTO','OTHER')),
    effective_from   DATE NOT NULL,
    effective_to     DATE,
    value            REAL,
    description      TEXT NOT NULL,
    source_url       TEXT,
    is_reviewed      BOOLEAN NOT NULL DEFAULT FALSE
);

-- Alerts are per crop now: onion and tomato at the same mandi on the same day are two alerts, not one.
-- Weather alerts stay crop-less (commodity_id NULL) so they still fire once per mandi per day.
ALTER TABLE app.alert_events ADD COLUMN IF NOT EXISTS commodity_id SMALLINT REFERENCES ref.commodities(id);
ALTER TABLE app.alert_events DROP CONSTRAINT IF EXISTS alert_events_user_id_market_id_rule_key_event_date_key;
CREATE UNIQUE INDEX IF NOT EXISTS alert_events_once
    ON app.alert_events (user_id, market_id, rule_key, event_date, coalesce(commodity_id, 0));
