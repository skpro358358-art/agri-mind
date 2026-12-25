-- Phase 2: weather points metadata, trade codes, idempotent policy seeds, forecast extras.
ALTER TABLE ref.countries RENAME COLUMN m49_code TO comtrade_code;   -- Comtrade uses 699 for India (M49 is 356)
ALTER TABLE ref.countries ADD COLUMN role TEXT;                      -- reporter | importer | competitor | aggregate

ALTER TABLE ext.weather_points ADD COLUMN taluka TEXT;
ALTER TABLE ext.weather_points ADD COLUMN geonames_id BIGINT;
ALTER TABLE ext.weather_points ADD COLUMN source TEXT;
ALTER TABLE ext.weather_daily  ADD COLUMN precip_prob REAL;          -- forecast only (%)

ALTER TABLE ext.policy_events ADD COLUMN seed_key TEXT UNIQUE;       -- stable key for curated rows

CREATE TABLE ml.feature_runs (
    id            BIGSERIAL PRIMARY KEY,
    feature_set   TEXT NOT NULL,
    commodity_id  SMALLINT NOT NULL REFERENCES ref.commodities(id),
    date_from     DATE NOT NULL,
    date_to       DATE NOT NULL,
    rows_written  INTEGER NOT NULL,
    n_features    INTEGER NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO ref.data_sources (code, name, base_url, access_type, priority, is_synthetic) VALUES
 ('pyholidays', 'python-holidays (India + state holidays)', 'https://pypi.org/project/holidays/', 'FILE', 30, FALSE)
ON CONFLICT (code) DO NOTHING;
