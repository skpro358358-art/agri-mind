-- Phase 3: plain-language summaries and the model actually used, stored with each forecast.
ALTER TABLE ml.forecasts ADD COLUMN summary JSONB;          -- {"en": "...", "hi": "...", "mr": "..."}
ALTER TABLE ml.forecasts ADD COLUMN model_name TEXT;        -- persistence | seasonal_naive | lightgbm
ALTER TABLE ml.forecasts ADD COLUMN low_confidence BOOLEAN NOT NULL DEFAULT FALSE;
