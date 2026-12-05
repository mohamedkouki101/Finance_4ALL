-- FinALL · Dimension 1 (Access): user-chosen access preferences
-- Owner module: backend/product_services/access (must match access/models.py)
-- Only what the user chose. Nothing inferred (no disability, literacy or income guess).
-- The language is not stored here: dimension 4 (ntf_preferences.language) owns it.

BEGIN;

CREATE TABLE IF NOT EXISTS acc_preferences (
    user_id              VARCHAR(64) PRIMARY KEY,
    interface_mode       VARCHAR(12) NOT NULL DEFAULT 'standard',  -- standard | simplified
    guided_help          BOOLEAN     NOT NULL DEFAULT FALSE,
    text_size            VARCHAR(8)  NOT NULL DEFAULT 'normal',    -- normal | large | xlarge
    high_contrast        BOOLEAN     NOT NULL DEFAULT FALSE,
    reduce_motion        BOOLEAN     NOT NULL DEFAULT FALSE,
    screen_reader_hints  BOOLEAN     NOT NULL DEFAULT FALSE,
    low_data             VARCHAR(4)  NOT NULL DEFAULT 'auto',      -- auto | on | off
    updated_at           TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

COMMIT;
