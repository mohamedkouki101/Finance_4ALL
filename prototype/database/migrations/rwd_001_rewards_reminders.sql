-- Dimension 2: rewards ledger (points are NOT money), challenges, preferences, payment reminders.
-- Generated from the SQLAlchemy models (prefix rwd_). Idempotent: safe to run twice.
-- No foreign keys to other teams' tables.

-- Column defaults are set by the application (SQLAlchemy), as in the dimension 4 migration.
CREATE TABLE IF NOT EXISTS rwd_challenge_enrollments (
    id SERIAL NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    code VARCHAR(32) NOT NULL,
    status VARCHAR(10) NOT NULL,
    joined_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    completed_at TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    CONSTRAINT uq_rwd_challenge UNIQUE (user_id, code)
);

CREATE INDEX IF NOT EXISTS ix_rwd_challenge_enrollments_user_id ON rwd_challenge_enrollments (user_id);

CREATE TABLE IF NOT EXISTS rwd_idempotency (
    id SERIAL NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    scope VARCHAR(64) NOT NULL,
    key VARCHAR(128) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    response JSON NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_rwd_idem UNIQUE (user_id, scope, key)
);

CREATE TABLE IF NOT EXISTS rwd_ledger (
    id SERIAL NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    points_delta INTEGER NOT NULL,
    rule_code VARCHAR(40) NOT NULL,
    rule_version VARCHAR(24) NOT NULL,
    source_key VARCHAR(120) NOT NULL,
    period_key VARCHAR(10),
    source_event_id VARCHAR(128),
    source_txn_id VARCHAR(128),
    reverses_entry_id INTEGER,
    details JSON NOT NULL,
    simulated BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_rwd_grant UNIQUE (user_id, rule_code, source_key)
);

CREATE INDEX IF NOT EXISTS ix_rwd_ledger_source_txn_id ON rwd_ledger (source_txn_id);

CREATE INDEX IF NOT EXISTS ix_rwd_ledger_user_id ON rwd_ledger (user_id);

CREATE TABLE IF NOT EXISTS rwd_payment_reminders (
    id SERIAL NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    label VARCHAR(60) NOT NULL,
    expected_amount_millimes BIGINT,
    schedule VARCHAR(8) NOT NULL,
    day_of_month INTEGER,
    weekday INTEGER,
    due_date DATE,
    remind_days_before INTEGER NOT NULL,
    active BOOLEAN NOT NULL,
    last_notified_due DATE,
    last_paid_due DATE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_rwd_payment_reminders_user_id ON rwd_payment_reminders (user_id);

CREATE TABLE IF NOT EXISTS rwd_preferences (
    user_id VARCHAR(64) NOT NULL,
    enabled BOOLEAN NOT NULL,
    show_level BOOLEAN NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (user_id)
);

CREATE TABLE IF NOT EXISTS rwd_processed_events (
    event_id VARCHAR(160) NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    kind VARCHAR(12) NOT NULL,
    status VARCHAR(16) NOT NULL,
    points_granted INTEGER NOT NULL,
    received_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (event_id)
);

CREATE INDEX IF NOT EXISTS ix_rwd_processed_events_user_id ON rwd_processed_events (user_id);
