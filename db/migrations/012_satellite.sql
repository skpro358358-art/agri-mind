-- Sentinel-2 vegetation index (NDVI) every 10 days around onion-belt weather points (Copernicus Data Space).
CREATE TABLE IF NOT EXISTS ext.ndvi (
    point_id      INTEGER NOT NULL REFERENCES ext.weather_points(id),
    date_from     DATE NOT NULL,
    date_to       DATE NOT NULL,
    ndvi_mean     REAL,
    ndvi_stdev    REAL,
    valid_px      INTEGER,               -- cloud-free land pixels used
    total_px      INTEGER,
    source        TEXT NOT NULL DEFAULT 'Sentinel-2 L2A (Copernicus Data Space)',
    fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (point_id, date_from)
);
