-- AUTONOMY (dimensions 5-6) complete feature: goals, category corrections, nudges, self-reports.
-- Owner: autonomy module. Still no balances or transactions: wallet data is read, never stored here.
-- Timestamps are naive UTC. Apply after aut_001_autonomy.sql.
BEGIN;

CREATE TABLE IF NOT EXISTS aut_category_overrides (
    id            VARCHAR(36)  PRIMARY KEY,
    user_id       VARCHAR(64)  NOT NULL,
    txn_id        VARCHAR(64),                               -- one transaction, or
    counterparty  VARCHAR(120),                              -- every transaction of this counterparty
    category      VARCHAR(32)  NOT NULL,
    created_at    TIMESTAMP    NOT NULL,
    updated_at    TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_override_txn UNIQUE (user_id, txn_id),
    CONSTRAINT uq_aut_override_counterparty UNIQUE (user_id, counterparty)
);
CREATE INDEX IF NOT EXISTS ix_aut_category_overrides_user_id ON aut_category_overrides (user_id);

COMMIT;
