-- Sentinel-1 radar: share of land around each onion-belt point that looks like open water, every 10 days.
CREATE TABLE IF NOT EXISTS ext.s1_water (
    point_id      INTEGER NOT NULL REFERENCES ext.weather_points(id),
    date_from     DATE NOT NULL,
    date_to       DATE NOT NULL,
    water_share   REAL,                  -- 0-1, NULL when no radar pass in the window
    valid_px      INTEGER,
    total_px      INTEGER,
    source        TEXT NOT NULL DEFAULT 'Sentinel-1 GRD IW VV (Copernicus Data Space)',
    fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (point_id, date_from)
);
