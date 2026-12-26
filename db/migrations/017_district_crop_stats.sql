-- District (and taluka) crop area and production as published, one row per source, season, year and estimate stage.
-- Kept apart from state estimates (data/seed/hort_estimates.csv): definitions and timing differ between series.
CREATE TABLE IF NOT EXISTS ext.district_crop_stats (
    id              BIGSERIAL PRIMARY KEY,
    crop            TEXT NOT NULL,
    state_code      TEXT NOT NULL,
    district        TEXT NOT NULL,
    taluka          TEXT,
    season          TEXT NOT NULL,         -- source's label: 'Whole Year', 'kharif', 'late kharif', 'rabi/summer', 'all'
    crop_year       TEXT NOT NULL,
    measure         TEXT NOT NULL CHECK (measure IN ('area_planted','area_final','area_normal','production','yield')),
    value           NUMERIC(14,2) NOT NULL,
    unit            TEXT NOT NULL,         -- 'ha', 't', 't/ha', 'kg/ha'
    stage           TEXT NOT NULL,         -- 'final', 'progress to date', 'normal', 'projection'
    as_of           DATE,
    source_key      TEXT NOT NULL REFERENCES ext.source_reliability(source_key),
    source_url      TEXT NOT NULL,
    note            TEXT,
    seed_key        TEXT UNIQUE,
    recorded_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
