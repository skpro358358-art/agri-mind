-- Every with/without test of a group of model inputs (app.ml.ablation), kept or rejected, so each decision to use an
-- input, or to leave it out at some horizons, is on record. Loaded from reports/ablation_<crop>.json on each run.
CREATE TABLE IF NOT EXISTS ml.input_tests (
    test_date        DATE NOT NULL,
    commodity        TEXT NOT NULL,
    input_group      TEXT NOT NULL,              -- e.g. 'export_policy', 'govt_buffer'
    columns          TEXT[] NOT NULL,
    model            TEXT NOT NULL,              -- model used for the test, e.g. 'lightgbm'
    folds            TEXT NOT NULL,              -- forecast dates, e.g. '2024-01-01..2026-09-01 every 120 days'
    max_tier         INT,
    horizon          INT NOT NULL,
    wape_with        NUMERIC,                    -- WAPE (%) with every input
    wape_without     NUMERIC,                    -- WAPE (%) with this group removed
    relative_gain    NUMERIC,                    -- (without - with) / without; positive = the group helps
    keep_overall     BOOLEAN,                    -- the test's overall rule
    rule             TEXT,
    source_file      TEXT,
    loaded_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (test_date, commodity, input_group, model, horizon)
);
