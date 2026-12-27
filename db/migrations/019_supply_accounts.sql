-- Stage B (proposal rev. 2, section 7): onion storage capacity, logistics movements, and the stock accounts that
-- Agri Mind derives from reported figures. Nothing here alters an existing table.
CREATE SCHEMA IF NOT EXISTS est;      -- Agri Mind estimates only; every row carries its method and inputs

-- Storage capacity as published, one row per figure. measure separates capacity from figures that are not capacity
-- (e.g. quantity actually stored, capacity added in a period, capacity planned), so capacity is never read as stock.
CREATE TABLE IF NOT EXISTS ext.storage_capacity (
    id            BIGSERIAL PRIMARY KEY,
    commodity     TEXT NOT NULL DEFAULT 'onion',
    geo           TEXT NOT NULL,               -- 'IN', 'MH', 'KA', 'WB', or a district name
    storage_type  TEXT NOT NULL,               -- 'all', 'scientific', 'small_structures', 'central_facilities'
    measure       TEXT NOT NULL CHECK (measure IN ('capacity','capacity_added','capacity_planned','quantity_stored')),
    quantity_t    NUMERIC(14,1) NOT NULL,
    units         INT,                         -- number of structures, where given
    period        TEXT NOT NULL,               -- year or span the figure refers to, e.g. '2015-16', '2016-17..2021-22'
    as_of         DATE NOT NULL,               -- publication date, or the date the page was checked if undated
    status        TEXT NOT NULL CHECK (status IN ('reported','planned')),
    description   TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    source_key    TEXT NOT NULL REFERENCES ext.source_reliability(source_key),
    seed_key      TEXT UNIQUE,
    recorded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Onion movements other than mandi arrivals: buffer rail rakes now; freight and vehicle indicators later.
CREATE TABLE IF NOT EXISTS ext.logistics_flows (
    id            BIGSERIAL PRIMARY KEY,
    commodity     TEXT NOT NULL DEFAULT 'onion',
    kind          TEXT NOT NULL CHECK (kind IN ('RAIL_RAKE','RAIL_SEASON','ROAD_SEASON','FREIGHT_INDEX','VEHICLE_INDEX')),
    event_date    DATE NOT NULL,               -- arrival (or dispatch, see status) date; season rows: date reported
    season        TEXT,                        -- PSF season, e.g. '2024-25'
    origin        TEXT,
    destination   TEXT,
    quantity_t    NUMERIC(12,2),
    rakes         INT,
    wagons        INT,
    agency        TEXT,
    status        TEXT NOT NULL CHECK (status IN ('arrived','dispatched','planned','cumulative')),
    is_buffer     BOOLEAN NOT NULL DEFAULT true,  -- government buffer stock (counted in the G account's releases)
    description   TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    source_key    TEXT NOT NULL REFERENCES ext.source_reliability(source_key),
    seed_key      TEXT UNIQUE,
    recorded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Monthly stock accounts (proposal rev. 2, section 2). Account 'G' (government buffer) is built from reported
-- procurement, releases and losses; C (commercial) and P (farmer) come with the sample panel. Flows are the change in
-- reported cumulative figures in the month they were REPORTED, not necessarily when they happened.
CREATE TABLE IF NOT EXISTS est.stock_accounts (
    account          TEXT NOT NULL CHECK (account IN ('G','C','P')),
    geo              TEXT NOT NULL DEFAULT 'IN',
    season           TEXT NOT NULL,
    month            DATE NOT NULL,           -- first day of the month; figures are as of its last day
    opening_t        NUMERIC(12,1),
    procured_t       NUMERIC(12,1),
    released_t       NUMERIC(12,1),
    lost_t           NUMERIC(12,1),
    closing_t        NUMERIC(12,1),           -- reported procured - reported released - reported lost
    closing_lo_t     NUMERIC(12,1),
    closing_hi_t     NUMERIC(12,1),
    procured_cum_t   NUMERIC(12,1),
    released_cum_t   NUMERIC(12,1),
    lost_cum_t       NUMERIC(12,1),
    last_report      DATE,                    -- newest source figure used for this month
    status           TEXT NOT NULL CHECK (status IN ('reported_balance','estimate')),
    method_version   TEXT NOT NULL,
    inputs           JSONB NOT NULL,          -- seed keys / source urls behind the month
    computed_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (account, geo, season, month, method_version)
);
