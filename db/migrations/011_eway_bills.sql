-- GST e-way bill statistics by state and month (GSTN, all goods; not crop-specific).
CREATE TABLE IF NOT EXISTS ext.eway_monthly (
    month           DATE NOT NULL,           -- first day of month
    state_code      TEXT NOT NULL,           -- ref.states.code (two letters), or OT for "Other Territory"
    flow            TEXT NOT NULL CHECK (flow IN ('WITHIN', 'OUTGOING', 'INCOMING')),
    suppliers       INTEGER,
    bills           BIGINT,
    value_rs_cr     NUMERIC(14,2),
    source_file     TEXT NOT NULL,
    loaded_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (state_code, flow, month)
);
