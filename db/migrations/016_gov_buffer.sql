-- Government onion buffer (Price Stabilisation Fund via NAFED/NCCF): procurement and stock movements, one row per
-- published figure. status keeps announced targets apart from actual procurement, and planned releases apart from
-- completed ones. Rows are never overwritten: a revised figure is a new row with recorded_at.
CREATE TABLE IF NOT EXISTS ext.gov_procurement (
    id            BIGSERIAL PRIMARY KEY,
    season        TEXT NOT NULL,                 -- PSF year, e.g. '2026-27' (rabi crop of that year)
    agency        TEXT NOT NULL,                 -- 'NAFED+NCCF', 'NAFED', 'NCCF', 'DoCA'
    event         TEXT NOT NULL CHECK (event IN ('TARGET','PROCUREMENT','PROCUREMENT_START','PROCUREMENT_PRICE','LOSS')),
    status        TEXT NOT NULL CHECK (status IN ('announced','actual','estimate')),
    quantity_t    NUMERIC(12,1),
    price         NUMERIC(10,2),
    price_unit    TEXT,                          -- 'INR_PER_QTL'
    date_from     DATE,
    as_of         DATE NOT NULL,                 -- the date the figure refers to (cumulative "by" date)
    state_code    TEXT,
    description   TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    source_key    TEXT NOT NULL REFERENCES ext.source_reliability(source_key),
    seed_key      TEXT UNIQUE,
    recorded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ext.gov_stock_movements (
    id            BIGSERIAL PRIMARY KEY,
    season        TEXT NOT NULL,
    agency        TEXT NOT NULL,
    event         TEXT NOT NULL CHECK (event IN ('RELEASE_START','RELEASED','RETAIL_PRICE','TRANSPORT','STOCK')),
    status        TEXT NOT NULL CHECK (status IN ('announced','planned','completed','actual','estimate')),
    quantity_t    NUMERIC(12,1),                 -- RELEASED: cumulative since the release began, as of as_of
    price         NUMERIC(10,2),
    price_unit    TEXT,                          -- 'INR_PER_KG'
    as_of         DATE NOT NULL,
    places        TEXT,                          -- cities / channels named in the source
    description   TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    source_key    TEXT NOT NULL REFERENCES ext.source_reliability(source_key),
    seed_key      TEXT UNIQUE,
    recorded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
