-- Phase 3 (trade and international): world production (FAOSTAT), daily exchange rates, fuel prices,
-- and market coordinates for transport estimates.

CREATE TABLE IF NOT EXISTS ext.world_production (
    item_code     INTEGER NOT NULL,              -- FAOSTAT item (403 = onions and shallots, dry)
    area          TEXT NOT NULL,                 -- FAOSTAT area name (country or aggregate such as World)
    area_m49      TEXT,
    year          SMALLINT NOT NULL,
    production_t  NUMERIC(14,0),
    flag          TEXT,                          -- FAOSTAT flag: A official, E estimated, I imputed, ...
    fetched_on    DATE NOT NULL DEFAULT current_date,
    PRIMARY KEY (item_code, area, year)
);

CREATE TABLE IF NOT EXISTS ext.fx_daily (
    rate_date     DATE NOT NULL,
    base          CHAR(3) NOT NULL,
    quote         CHAR(3) NOT NULL,
    rate          NUMERIC(12,6) NOT NULL,
    source        TEXT NOT NULL,
    PRIMARY KEY (base, quote, rate_date)
);

ALTER TABLE ref.markets ADD COLUMN IF NOT EXISTS geo_source TEXT;   -- how latitude/longitude were found
