-- Score every published forecast against what actually happened (live track record).
-- base_value: the price/arrival level the forecast started from (needed for direction hits).
-- raw_confidence: confidence before calibration (app.ml.reliability), kept for audit.
ALTER TABLE ml.forecasts ADD COLUMN IF NOT EXISTS base_value NUMERIC(14,2);
ALTER TABLE ml.forecasts ADD COLUMN IF NOT EXISTS raw_confidence REAL;

CREATE TABLE IF NOT EXISTS ml.forecast_scores (
    issue_date       DATE NOT NULL,
    horizon_days     SMALLINT NOT NULL,
    market_id        INTEGER NOT NULL REFERENCES ref.markets(id),
    commodity_id     SMALLINT NOT NULL REFERENCES ref.commodities(id),
    target           TEXT NOT NULL CHECK (target IN ('PRICE','ARRIVAL')),
    target_date      DATE NOT NULL,
    model_name       TEXT,
    base_value       NUMERIC(14,2),
    p10              NUMERIC(12,2) NOT NULL,
    p50              NUMERIC(12,2) NOT NULL,
    p90              NUMERIC(12,2) NOT NULL,
    direction        TEXT NOT NULL,
    confidence       REAL NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('SCORED','NO_ACTUAL')),
    actual           NUMERIC(14,2),          -- main-yard value on target_date, or last report <= 3 days before
    actual_date      DATE,
    abs_pct_error    REAL,
    in_band          BOOLEAN,                -- actual within P10..P90
    direction_actual TEXT,
    direction_hit    BOOLEAN,
    scored_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (issue_date, horizon_days, market_id, commodity_id, target)
);
CREATE INDEX IF NOT EXISTS forecast_scores_target_date ON ml.forecast_scores (target_date DESC);
