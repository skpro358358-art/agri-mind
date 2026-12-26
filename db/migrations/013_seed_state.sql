-- Which version of a seed file was last applied, so a changed file can trigger one-off work (e.g. rebuilding features).
CREATE TABLE IF NOT EXISTS ext.seed_state (
    name        TEXT PRIMARY KEY,
    sha256      TEXT NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
