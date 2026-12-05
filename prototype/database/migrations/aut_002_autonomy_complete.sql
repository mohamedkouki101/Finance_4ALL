-- AUTONOMY (dimensions 5-6) complete feature: goals, category corrections, nudges, self-reports.
-- Owner: autonomy module. Still no balances or transactions: wallet data is read, never stored here.
-- Timestamps are naive UTC. Apply after aut_001_autonomy.sql.
BEGIN;

-- The learner may explain a simulation decision in their own words (max 600 chars, deletable).
ALTER TABLE aut_simulation_sessions ADD COLUMN IF NOT EXISTS explanation TEXT;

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

CREATE TABLE IF NOT EXISTS aut_savings_goals (
    id               VARCHAR(36)  PRIMARY KEY,
    user_id          VARCHAR(64)  NOT NULL,
    label            VARCHAR(60)  NOT NULL,
    target           INTEGER      NOT NULL,                  -- millimes
    target_date      DATE,
    status           VARCHAR(12)  NOT NULL DEFAULT 'active', -- active | achieved | archived
    idempotency_key  VARCHAR(128),
    request_hash     VARCHAR(64),
    created_at       TIMESTAMP    NOT NULL,
    updated_at       TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_goal_key UNIQUE (user_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_aut_savings_goals_user_id ON aut_savings_goals (user_id);

CREATE TABLE IF NOT EXISTS aut_goal_entries (
    id               VARCHAR(36)  PRIMARY KEY,                -- self-reported, never a money movement
    goal_id          VARCHAR(36)  NOT NULL REFERENCES aut_savings_goals (id),
    user_id          VARCHAR(64)  NOT NULL,
    amount           INTEGER      NOT NULL,                  -- millimes, negative = taken back
    entered_on       DATE         NOT NULL,
    idempotency_key  VARCHAR(128),
    request_hash     VARCHAR(64),
    created_at       TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_goal_entry_key UNIQUE (user_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_aut_goal_entries_goal_id ON aut_goal_entries (goal_id);
CREATE INDEX IF NOT EXISTS ix_aut_goal_entries_user_id ON aut_goal_entries (user_id);

ALTER TABLE aut_learner_profiles ADD COLUMN IF NOT EXISTS nudges_enabled BOOLEAN NOT NULL DEFAULT TRUE;

CREATE TABLE IF NOT EXISTS aut_nudge_dismissals (
    id            VARCHAR(36)  PRIMARY KEY,
    user_id       VARCHAR(64)  NOT NULL,
    nudge_key     VARCHAR(128) NOT NULL,                     -- e.g. explain_mistakes:<attempt id>
    dismissed_at  TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_nudge_dismissal UNIQUE (user_id, nudge_key)
);
CREATE INDEX IF NOT EXISTS ix_aut_nudge_dismissals_user_id ON aut_nudge_dismissals (user_id);

CREATE TABLE IF NOT EXISTS aut_self_reports (
    id          VARCHAR(36)  PRIMARY KEY,                    -- self-reported behaviour, one row per ISO week
    user_id     VARCHAR(64)  NOT NULL,
    week_start  DATE         NOT NULL,                       -- Monday
    answers     JSON         NOT NULL,                       -- {tracked_spending, kept_budget, set_aside, checked_offer}
    created_at  TIMESTAMP    NOT NULL,
    updated_at  TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_self_report_week UNIQUE (user_id, week_start)
);
CREATE INDEX IF NOT EXISTS ix_aut_self_reports_user_id ON aut_self_reports (user_id);

COMMIT;
