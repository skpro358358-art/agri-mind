-- How far each data source can be trusted, so every figure can carry a confidence label.
CREATE TABLE IF NOT EXISTS ext.source_reliability (
    source_key        TEXT PRIMARY KEY,           -- e.g. 'pib', 'press', 'des_apy', 'dafw_hort', 'agri_mind_estimate'
    name              TEXT NOT NULL,
    kind              TEXT NOT NULL CHECK (kind IN ('official_final','official_advance','official_release',
                                                    'press_quoting_official','press_other','agri_mind_estimate')),
    confidence        TEXT NOT NULL CHECK (confidence IN ('high','medium','low')),
    typical_delay     TEXT,
    notes             TEXT,
    last_checked      DATE
);
