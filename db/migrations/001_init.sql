-- Agri Mind: initial schema (PostgreSQL 16 + TimescaleDB 2.x)
-- Schemas: ref (reference), raw (ingestion audit), mkt (market data), ext (external drivers),
--          ml (features, models, forecasts), app (users, subscriptions, notifications)

-- TimescaleDB is optional: used when available (prod/docker), skipped otherwise (plain Postgres in tests).
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb') THEN
    CREATE EXTENSION IF NOT EXISTS timescaledb;
  END IF;
END $$;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE SCHEMA IF NOT EXISTS ref;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS mkt;
CREATE SCHEMA IF NOT EXISTS ext;
CREATE SCHEMA IF NOT EXISTS ml;
CREATE SCHEMA IF NOT EXISTS app;

-- =====================================================================
-- REF: geography, markets, commodities, sources
-- =====================================================================
CREATE TABLE ref.states (
    id              SMALLSERIAL PRIMARY KEY,
    code            TEXT UNIQUE NOT NULL,          -- ISO 3166-2:IN suffix, e.g. 'MH'
    name            TEXT NOT NULL,
    names_i18n      JSONB NOT NULL DEFAULT '{}'    -- {"mr":"महाराष्ट्र","hi":"महाराष्ट्र"}
);

CREATE TABLE ref.districts (
    id              SERIAL PRIMARY KEY,
    state_id        SMALLINT NOT NULL REFERENCES ref.states(id),
    lgd_code        INTEGER UNIQUE,                -- Local Government Directory code
    name            TEXT NOT NULL,
    names_i18n      JSONB NOT NULL DEFAULT '{}',
    UNIQUE (state_id, name)
);

CREATE TABLE ref.markets (
    id               SERIAL PRIMARY KEY,
    district_id      INTEGER NOT NULL REFERENCES ref.districts(id),
    parent_market_id INTEGER REFERENCES ref.markets(id),   -- sub-yard -> main APMC
    name             TEXT NOT NULL,
    names_i18n       JSONB NOT NULL DEFAULT '{}',
    market_type      TEXT NOT NULL DEFAULT 'APMC'
                     CHECK (market_type IN ('APMC','SUB_YARD','PRIVATE','TERMINAL','ENAM')),
    agmarknet_code   TEXT UNIQUE,
    enam_code        TEXT UNIQUE,
    msamb_code       TEXT UNIQUE,
    latitude         NUMERIC(9,6),
    longitude        NUMERIC(9,6),
    priority_tier    SMALLINT NOT NULL DEFAULT 3 CHECK (priority_tier BETWEEN 1 AND 3),
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (district_id, name)
);
CREATE INDEX markets_name_trgm ON ref.markets USING gin (name gin_trgm_ops);

CREATE TABLE ref.data_sources (
    id               SMALLSERIAL PRIMARY KEY,
    code             TEXT UNIQUE NOT NULL,          -- 'agmarknet','datagovin','msamb',...
    name             TEXT NOT NULL,
    base_url         TEXT,
    access_type      TEXT NOT NULL CHECK (access_type IN ('API','FILE','WEB','MANUAL','SYNTHETIC')),
    license_note     TEXT,
    priority         SMALLINT NOT NULL DEFAULT 50,  -- lower wins in canonical view
    is_synthetic     BOOLEAN NOT NULL DEFAULT FALSE,
    is_enabled       BOOLEAN NOT NULL DEFAULT TRUE
);

-- Every spelling a source uses for a market maps to one canonical market.
CREATE TABLE ref.market_aliases (
    id               SERIAL PRIMARY KEY,
    source_id        SMALLINT NOT NULL REFERENCES ref.data_sources(id),
    raw_state        TEXT,
    raw_district     TEXT,
    raw_name         TEXT NOT NULL,
    market_id        INTEGER REFERENCES ref.markets(id),  -- NULL = awaiting admin review
    match_method     TEXT CHECK (match_method IN ('EXACT','CODE','FUZZY','MANUAL','AUTO_NEW')),
    match_score      REAL,
    reviewed_by      UUID,
    reviewed_at      TIMESTAMPTZ,
    UNIQUE (source_id, raw_state, raw_district, raw_name)
);

CREATE TABLE ref.commodities (
    id               SMALLSERIAL PRIMARY KEY,
    code             TEXT UNIQUE NOT NULL,          -- 'onion','tomato',...
    name             TEXT NOT NULL,
    names_i18n       JSONB NOT NULL DEFAULT '{}',
    category         TEXT NOT NULL CHECK (category IN ('VEGETABLE','FRUIT','SPICE','OTHER')),
    hs_codes         TEXT[] NOT NULL DEFAULT '{}',  -- e.g. {'070310'}
    agmarknet_code   TEXT,
    is_active        BOOLEAN NOT NULL DEFAULT FALSE, -- admin-configurable
    sort_order       SMALLINT NOT NULL DEFAULT 100
);

CREATE TABLE ref.varieties (
    id               SERIAL PRIMARY KEY,
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    name             TEXT NOT NULL,                 -- 'Red','White','Bangalore-Samall','Pole','Local'
    aliases          TEXT[] NOT NULL DEFAULT '{}',
    UNIQUE (commodity_id, name)
);

CREATE TABLE ref.countries (
    iso3             CHAR(3) PRIMARY KEY,
    name             TEXT NOT NULL,
    currency         CHAR(3),
    m49_code         SMALLINT                       -- UN Comtrade partner code
);

CREATE TABLE ref.calendar_events (
    id               SERIAL PRIMARY KEY,
    event_date       DATE NOT NULL,
    end_date         DATE,
    name             TEXT NOT NULL,
    event_type       TEXT NOT NULL CHECK (event_type IN ('FESTIVAL','HOLIDAY','MARKET_CLOSURE','ELECTION','CROP_STAGE')),
    state_id         SMALLINT REFERENCES ref.states(id),   -- NULL = national
    market_id        INTEGER REFERENCES ref.markets(id),   -- market-specific closures/strikes
    meta             JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX calendar_events_date ON ref.calendar_events (event_date);

-- =====================================================================
-- RAW: ingestion audit trail
-- =====================================================================
CREATE TABLE raw.ingestion_runs (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id        SMALLINT NOT NULL REFERENCES ref.data_sources(id),
    flow_name        TEXT NOT NULL,
    params           JSONB NOT NULL DEFAULT '{}',
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    status           TEXT NOT NULL DEFAULT 'RUNNING'
                     CHECK (status IN ('RUNNING','SUCCESS','PARTIAL','FAILED')),
    rows_fetched     INTEGER NOT NULL DEFAULT 0,
    rows_loaded      INTEGER NOT NULL DEFAULT 0,
    rows_rejected    INTEGER NOT NULL DEFAULT 0,
    error            TEXT
);
CREATE INDEX ingestion_runs_source_time ON raw.ingestion_runs (source_id, started_at DESC);

CREATE TABLE raw.raw_files (
    id               BIGSERIAL PRIMARY KEY,
    run_id           UUID NOT NULL REFERENCES raw.ingestion_runs(id),
    object_key       TEXT NOT NULL,                 -- s3://agri-mind-raw/<source>/<yyyy>/<mm>/<dd>/<run>.json
    sha256           CHAR(64) NOT NULL,
    bytes            BIGINT NOT NULL,
    fetched_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE raw.rejected_rows (
    id               BIGSERIAL PRIMARY KEY,
    run_id           UUID NOT NULL REFERENCES raw.ingestion_runs(id),
    payload          JSONB NOT NULL,
    reasons          TEXT[] NOT NULL
);

-- =====================================================================
-- MKT: prices and arrivals (one row per source per market-day)
-- =====================================================================
CREATE TABLE mkt.market_prices (
    price_date       DATE        NOT NULL,
    market_id        INTEGER     NOT NULL REFERENCES ref.markets(id),
    commodity_id     SMALLINT    NOT NULL REFERENCES ref.commodities(id),
    variety_id       INTEGER     NOT NULL REFERENCES ref.varieties(id),
    grade            TEXT        NOT NULL DEFAULT 'FAQ',
    source_id        SMALLINT    NOT NULL REFERENCES ref.data_sources(id),
    arrival_tonnes   NUMERIC(12,2),                 -- NULL = not reported (not zero)
    min_price        NUMERIC(10,2),                 -- Rs / quintal
    modal_price      NUMERIC(10,2),
    max_price        NUMERIC(10,2),
    quality_flags    INTEGER     NOT NULL DEFAULT 0, -- bitmask, see docs/DB_SCHEMA.md
    is_synthetic     BOOLEAN     NOT NULL DEFAULT FALSE,
    run_id           UUID        REFERENCES raw.ingestion_runs(id),
    loaded_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (market_id, commodity_id, variety_id, grade, source_id, price_date),
    CHECK (min_price IS NULL OR max_price IS NULL OR min_price <= max_price)
);
CREATE INDEX market_prices_comm_date ON mkt.market_prices (commodity_id, price_date DESC);

-- Best row per key by source priority, skipping rows flagged as rejected (bit 1).
CREATE VIEW mkt.v_prices_canonical AS
SELECT DISTINCT ON (p.market_id, p.commodity_id, p.variety_id, p.grade, p.price_date)
       p.*
FROM mkt.market_prices p
JOIN ref.data_sources s ON s.id = p.source_id
WHERE (p.quality_flags & 1) = 0
ORDER BY p.market_id, p.commodity_id, p.variety_id, p.grade, p.price_date,
         s.priority ASC, p.loaded_at DESC;

-- =====================================================================
-- EXT: weather, trade, policy, news, macro
-- =====================================================================
CREATE TABLE ext.weather_points (
    id               SERIAL PRIMARY KEY,
    name             TEXT NOT NULL,
    latitude         NUMERIC(9,6) NOT NULL,
    longitude        NUMERIC(9,6) NOT NULL,
    district_id      INTEGER REFERENCES ref.districts(id),
    UNIQUE (latitude, longitude)
);

-- Which weather points feed a market (its supply catchment), with weights.
CREATE TABLE ext.market_catchments (
    market_id        INTEGER NOT NULL REFERENCES ref.markets(id),
    point_id         INTEGER NOT NULL REFERENCES ext.weather_points(id),
    weight           REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (market_id, point_id)
);

CREATE TABLE ext.weather_daily (
    obs_date         DATE NOT NULL,
    point_id         INTEGER NOT NULL REFERENCES ext.weather_points(id),
    source_id        SMALLINT NOT NULL REFERENCES ref.data_sources(id),
    issued_on        DATE NOT NULL,                 -- = obs_date for observations; forecast issue date otherwise
    is_forecast      BOOLEAN NOT NULL DEFAULT FALSE,
    tmin_c           REAL, tmax_c REAL, rain_mm REAL, rh_mean REAL,
    soil_moisture    REAL, et0_mm REAL, wind_max_kmh REAL,
    PRIMARY KEY (point_id, source_id, issued_on, obs_date)
);

CREATE TABLE ext.trade_flows (
    period_month     DATE NOT NULL,                 -- first day of month
    reporter_iso3    CHAR(3) NOT NULL REFERENCES ref.countries(iso3),
    partner_iso3     CHAR(3) NOT NULL REFERENCES ref.countries(iso3),
    hs_code          TEXT NOT NULL,
    flow             TEXT NOT NULL CHECK (flow IN ('EXPORT','IMPORT')),
    qty_kg           NUMERIC(16,0),
    value_usd        NUMERIC(16,2),
    source_id        SMALLINT NOT NULL REFERENCES ref.data_sources(id),
    run_id           UUID REFERENCES raw.ingestion_runs(id),
    PRIMARY KEY (reporter_iso3, partner_iso3, hs_code, flow, source_id, period_month)
);

CREATE TABLE ext.policy_events (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type       TEXT NOT NULL CHECK (event_type IN (
                       'EXPORT_BAN','EXPORT_BAN_LIFTED','EXPORT_DUTY','MEP','STOCK_LIMIT',
                       'IMPORT_OPENING','BUFFER_PROCUREMENT','BUFFER_RELEASE','SUBSIDY','MSP',
                       'IMPORTER_BAN','IMPORTER_DUTY','MARKET_STRIKE','OTHER')),
    commodity_id     SMALLINT REFERENCES ref.commodities(id),
    country_iso3     CHAR(3) REFERENCES ref.countries(iso3),  -- IND for domestic policy
    state_id         SMALLINT REFERENCES ref.states(id),
    effective_from   DATE NOT NULL,
    effective_to     DATE,
    value            NUMERIC(12,2),                 -- e.g. 40 (percent), 800 (USD/t MEP)
    unit             TEXT,                          -- 'PERCENT','USD_PER_TONNE','TONNES'
    description      TEXT NOT NULL,
    source_url       TEXT,
    extracted_by     TEXT NOT NULL DEFAULT 'MANUAL' CHECK (extracted_by IN ('MANUAL','LLM','RULE')),
    confidence       REAL,
    is_reviewed      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX policy_events_comm_date ON ext.policy_events (commodity_id, effective_from);

CREATE TABLE ext.news_items (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url              TEXT UNIQUE NOT NULL,
    title            TEXT NOT NULL,
    lang             CHAR(2),
    published_at     TIMESTAMPTZ NOT NULL,
    outlet           TEXT,
    commodity_ids    SMALLINT[] NOT NULL DEFAULT '{}',
    sentiment        REAL,                          -- -1..1
    policy_event_id  UUID REFERENCES ext.policy_events(id)
);
CREATE INDEX news_items_published ON ext.news_items (published_at DESC);

CREATE TABLE ext.macro_series (
    series_code      TEXT NOT NULL,                 -- 'USDINR','DIESEL_DELHI','CPI_VEG','ONI'
    obs_date         DATE NOT NULL,
    value            NUMERIC(14,4) NOT NULL,
    source_id        SMALLINT NOT NULL REFERENCES ref.data_sources(id),
    PRIMARY KEY (series_code, obs_date, source_id)
);

-- =====================================================================
-- ML: features, models, forecasts
-- =====================================================================
CREATE TABLE ml.features_daily (
    feature_date     DATE NOT NULL,
    market_id        INTEGER NOT NULL REFERENCES ref.markets(id),
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    feature_set      TEXT NOT NULL,                 -- e.g. 'v1'
    features         JSONB NOT NULL,
    PRIMARY KEY (market_id, commodity_id, feature_set, feature_date)
);

CREATE TABLE ml.model_versions (
    id               SERIAL PRIMARY KEY,
    target           TEXT NOT NULL CHECK (target IN ('PRICE','ARRIVAL')),
    algorithm        TEXT NOT NULL,                 -- 'lightgbm','sarimax','tft','ensemble'
    commodity_id     SMALLINT REFERENCES ref.commodities(id),
    mlflow_run_id    TEXT,
    status           TEXT NOT NULL DEFAULT 'CANDIDATE'
                     CHECK (status IN ('CANDIDATE','CHALLENGER','CHAMPION','RETIRED')),
    trained_until    DATE NOT NULL,
    metrics          JSONB NOT NULL DEFAULT '{}',   -- per-horizon MAPE, pinball, directional acc.
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ml.forecasts (
    issue_date       DATE NOT NULL,
    target_date      DATE NOT NULL,
    horizon_days     SMALLINT NOT NULL,             -- 0, 7, 14, 28
    level            TEXT NOT NULL CHECK (level IN ('MARKET','STATE','NATIONAL')),
    market_id        INTEGER REFERENCES ref.markets(id),
    state_id         SMALLINT REFERENCES ref.states(id),
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    target           TEXT NOT NULL CHECK (target IN ('PRICE','ARRIVAL')),
    p10              NUMERIC(12,2) NOT NULL,
    p50              NUMERIC(12,2) NOT NULL,
    p90              NUMERIC(12,2) NOT NULL,
    direction        TEXT NOT NULL CHECK (direction IN ('UP','DOWN','STABLE')),
    confidence       REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    drivers          JSONB NOT NULL DEFAULT '[]',   -- [{"key":"rain_nashik_7d","impact_pct":8.1}]
    model_version_id INTEGER NOT NULL REFERENCES ml.model_versions(id),
    is_synthetic     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (p10 <= p50 AND p50 <= p90)
);
CREATE UNIQUE INDEX forecasts_key ON ml.forecasts
    (issue_date, horizon_days, level, COALESCE(market_id, 0), COALESCE(state_id, 0), commodity_id, target);

-- =====================================================================
-- APP: users, subscriptions, alerts, notifications
-- =====================================================================
CREATE TABLE app.users (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_hash       CHAR(64) UNIQUE NOT NULL,      -- HMAC-SHA256(phone, PEPPER) for lookup
    phone_enc        BYTEA NOT NULL,                -- pgp_sym_encrypt(phone, KEY)
    role             TEXT NOT NULL DEFAULT 'FARMER' CHECK (role IN ('FARMER','TRADER','EXPORTER','FPO','ADMIN')),
    display_name     TEXT,
    language         CHAR(2) NOT NULL DEFAULT 'mr' CHECK (language IN ('mr','hi','en','gu','kn','te','ta')),
    timezone         TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    state_id         SMALLINT REFERENCES ref.states(id),
    district_id      INTEGER REFERENCES ref.districts(id),
    consent_at       TIMESTAMPTZ NOT NULL,
    consent_version  TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    deletion_requested_at TIMESTAMPTZ
);

CREATE TABLE app.devices (
    id               BIGSERIAL PRIMARY KEY,
    user_id          UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    fcm_token        TEXT UNIQUE NOT NULL,
    platform         TEXT CHECK (platform IN ('android','ios','web')),
    last_seen_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE app.subscriptions (
    user_id          UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    market_id        INTEGER NOT NULL REFERENCES ref.markets(id),
    PRIMARY KEY (user_id, commodity_id, market_id)
);

CREATE TABLE app.notification_prefs (
    user_id          UUID PRIMARY KEY REFERENCES app.users(id) ON DELETE CASCADE,
    daily_brief      BOOLEAN NOT NULL DEFAULT TRUE,
    brief_local_time TIME NOT NULL DEFAULT '07:00',
    quiet_start      TIME DEFAULT '21:00',
    quiet_end        TIME DEFAULT '06:30',
    channels         TEXT[] NOT NULL DEFAULT '{push}'  -- push, sms, whatsapp
);

CREATE TABLE app.alert_rules (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    market_id        INTEGER REFERENCES ref.markets(id),
    rule_type        TEXT NOT NULL CHECK (rule_type IN ('PRICE_ABOVE','PRICE_BELOW','PCT_CHANGE','ARRIVAL_SURGE','POLICY','WEATHER')),
    threshold        NUMERIC(12,2),
    is_active        BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE app.notifications (
    id               BIGSERIAL PRIMARY KEY,
    user_id          UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('DAILY_BRIEF','ALERT','SYSTEM')),
    channel          TEXT NOT NULL CHECK (channel IN ('push','sms','whatsapp')),
    scheduled_for    TIMESTAMPTZ NOT NULL,
    payload          JSONB NOT NULL,
    status           TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED','SENT','FAILED','SKIPPED')),
    sent_at          TIMESTAMPTZ,
    error            TEXT
);
CREATE INDEX notifications_due ON app.notifications (status, scheduled_for);


-- =====================================================================
-- TimescaleDB hypertables + compression (only when the extension is installed)
-- =====================================================================
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
    PERFORM create_hypertable('mkt.market_prices', 'price_date', chunk_time_interval => INTERVAL '90 days');
    PERFORM create_hypertable('ext.weather_daily', 'obs_date',   chunk_time_interval => INTERVAL '180 days');
    PERFORM create_hypertable('ml.features_daily', 'feature_date', chunk_time_interval => INTERVAL '180 days');
    PERFORM create_hypertable('ml.forecasts',      'issue_date', chunk_time_interval => INTERVAL '90 days');
    EXECUTE 'ALTER TABLE mkt.market_prices SET (timescaledb.compress, timescaledb.compress_segmentby = ''commodity_id, market_id'')';
    PERFORM add_compression_policy('mkt.market_prices', INTERVAL '180 days');
  END IF;
END $$;

-- =====================================================================
-- Seed: data sources
-- =====================================================================
INSERT INTO ref.data_sources (code, name, base_url, access_type, priority, is_synthetic) VALUES
 ('msamb',     'Maharashtra State Agri Marketing Board', 'https://www.msamb.com',      'WEB',  10, FALSE),
 ('agmarknet', 'Agmarknet',                              'https://agmarknet.gov.in',   'WEB',  20, FALSE),
 ('datagovin', 'data.gov.in mandi price API',            'https://data.gov.in',        'API',  25, FALSE),
 ('enam',      'e-NAM',                                  'https://enam.gov.in',        'WEB',  30, FALSE),
 ('nhrdf',     'NHRDF',                                  'https://nhrdf.org',          'WEB',  40, FALSE),
 ('openmeteo', 'Open-Meteo',                             'https://open-meteo.com',     'API',  20, FALSE),
 ('nasapower', 'NASA POWER',                             'https://power.larc.nasa.gov','API',  30, FALSE),
 ('comtrade',  'UN Comtrade',                            'https://comtradeplus.un.org','API',  20, FALSE),
 ('manual',    'Admin manual entry',                     NULL,                         'MANUAL',50, FALSE),
 ('sample',    'Synthetic development sample',           NULL,                         'SYNTHETIC',99, TRUE);
