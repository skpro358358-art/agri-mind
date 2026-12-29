-- World's top onion exporters (Global tab): yearly exports by every country that reports to UN Comtrade,
-- to the world and, for the largest exporters, to each buyer. Keyed by Comtrade area codes, not ISO3,
-- because most exporters and buyers are not in ref.countries; names come from data/seed/comtrade_areas.csv.

CREATE TABLE IF NOT EXISTS ext.trade_annual (
    year            SMALLINT NOT NULL,
    reporter_code   INTEGER  NOT NULL,              -- Comtrade area code of the exporting country (India = 699)
    partner_code    INTEGER  NOT NULL,              -- 0 = World
    hs_code         TEXT     NOT NULL,
    flow            TEXT     NOT NULL CHECK (flow IN ('EXPORT','IMPORT')),
    qty_kg          NUMERIC(16,0),
    value_usd       NUMERIC(16,2),
    fetched_on      DATE     NOT NULL DEFAULT current_date,
    PRIMARY KEY (hs_code, flow, year, reporter_code, partner_code)
);

CREATE INDEX IF NOT EXISTS trade_annual_world ON ext.trade_annual (hs_code, flow, year) WHERE partner_code = 0;
