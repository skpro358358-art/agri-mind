-- Chance of a rise / a fall (calibrated on the backtest; NULL when there was no mapping), and a forecast archive:
-- a re-run on the same day replaces that day's forecasts in ml.forecasts, so the replaced rows are copied here first.
-- Nothing is ever deleted from the archive: together the two tables hold every forecast ever published.
ALTER TABLE ml.forecasts ADD COLUMN prob_up REAL;
ALTER TABLE ml.forecasts ADD COLUMN prob_down REAL;
CREATE TABLE ml.forecast_archive (LIKE ml.forecasts INCLUDING DEFAULTS);
ALTER TABLE ml.forecast_archive ADD COLUMN archived_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX forecast_archive_issue ON ml.forecast_archive (issue_date, commodity_id, horizon_days);
