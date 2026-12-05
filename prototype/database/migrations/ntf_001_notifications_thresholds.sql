-- FinALL · Dimension 4 (Quality & security): notifications, spending thresholds, security engine, audit
-- Owner module: backend/product-services/notifications (must match notifications/models.py)
-- Derived/app data only. No balances, no ledger copy: Fineract stays the source of truth.
-- Timestamps are UTC stored WITHOUT time zone. Amounts are integer millimes (1 DT = 1000).
-- Device ids / regions are stored ONLY as salted SHA-256 hashes, and only with user consent.

BEGIN;

CREATE TABLE IF NOT EXISTS ntf_event_inbox (
    event_id         VARCHAR(128) PRIMARY KEY,         -- idempotency key
    user_id          VARCHAR(64)  NOT NULL,
    txn_id           VARCHAR(128) NOT NULL,
    payload          JSON         NOT NULL,            -- device/region hashed or dropped
    status           VARCHAR(16)  NOT NULL DEFAULT 'received',  -- received | processed | failed
    attempts         INTEGER      NOT NULL DEFAULT 0,
    duplicate_count  INTEGER      NOT NULL DEFAULT 0,
    last_error       VARCHAR(200),
    received_at      TIMESTAMP    NOT NULL,
    processed_at     TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_ntf_event_inbox_user_id ON ntf_event_inbox (user_id);
CREATE INDEX IF NOT EXISTS ix_ntf_event_inbox_txn_id  ON ntf_event_inbox (txn_id);
CREATE INDEX IF NOT EXISTS ix_ntf_event_inbox_status  ON ntf_event_inbox (status);

CREATE TABLE IF NOT EXISTS ntf_observed_spending (
    id                  VARCHAR(36)  PRIMARY KEY,
    user_id             VARCHAR(64)  NOT NULL,
    txn_id              VARCHAR(128) NOT NULL,         -- Fineract transaction id (provenance)
    amount_millimes     BIGINT       NOT NULL,
    category            VARCHAR(40),
    counterparty_label  VARCHAR(60),
    status              VARCHAR(12)  NOT NULL DEFAULT 'completed',  -- completed | failed
    occurred_at         TIMESTAMP    NOT NULL,
    reversed            BOOLEAN      NOT NULL DEFAULT FALSE,
    source_event_id     VARCHAR(128) NOT NULL,
    reversal_event_id   VARCHAR(128),
    simulated           BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP    NOT NULL,
    CONSTRAINT uq_ntf_spending_user_txn UNIQUE (user_id, txn_id)
);
CREATE INDEX IF NOT EXISTS ix_ntf_observed_spending_user_id     ON ntf_observed_spending (user_id);
CREATE INDEX IF NOT EXISTS ix_ntf_observed_spending_occurred_at ON ntf_observed_spending (occurred_at);

CREATE TABLE IF NOT EXISTS ntf_spending_thresholds (
    id               VARCHAR(36) PRIMARY KEY,
    user_id          VARCHAR(64) NOT NULL,
    kind             VARCHAR(24) NOT NULL,              -- single_transaction | period_total
    period           VARCHAR(8),                        -- day | week | month
    amount_millimes  BIGINT      NOT NULL,
    category         VARCHAR(40),
    warn_at_percent  INTEGER,
    label            VARCHAR(60),
    active           BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMP   NOT NULL,
    updated_at       TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ntf_spending_thresholds_user_id ON ntf_spending_thresholds (user_id);

CREATE TABLE IF NOT EXISTS ntf_preferences (
    user_id                   VARCHAR(64) PRIMARY KEY,
    language                  VARCHAR(2)  NOT NULL DEFAULT 'fr',
    transaction_receipts      BOOLEAN     NOT NULL DEFAULT TRUE,
    threshold_alerts          BOOLEAN     NOT NULL DEFAULT TRUE,
    push_simulated            BOOLEAN     NOT NULL DEFAULT TRUE,
    sms_simulated             BOOLEAN     NOT NULL DEFAULT FALSE,
    lock_screen_details       BOOLEAN     NOT NULL DEFAULT FALSE,
    quiet_hours_start         VARCHAR(5),               -- HH:MM Tunis time
    quiet_hours_end           VARCHAR(5),
    security_signals_consent  BOOLEAN     NOT NULL DEFAULT FALSE,
    learning_suggestions      BOOLEAN     NOT NULL DEFAULT FALSE,   -- opt-in nudges via notify_user
    updated_at                TIMESTAMP   NOT NULL
);

CREATE TABLE IF NOT EXISTS ntf_notifications (
    id               VARCHAR(36)  PRIMARY KEY,
    user_id          VARCHAR(64)  NOT NULL,
    type             VARCHAR(32)  NOT NULL,
    title            VARCHAR(120) NOT NULL,
    body             TEXT         NOT NULL,
    language         VARCHAR(2)   NOT NULL,
    data             JSON         NOT NULL,
    dedupe_key       VARCHAR(200) NOT NULL,
    source_event_id  VARCHAR(128),
    source_txn_id    VARCHAR(128),
    threshold_id     VARCHAR(36),
    rule_version     VARCHAR(32)  NOT NULL,
    simulated        BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMP    NOT NULL,
    read_at          TIMESTAMP,
    CONSTRAINT uq_ntf_notification_dedupe UNIQUE (user_id, dedupe_key)
);
CREATE INDEX IF NOT EXISTS ix_ntf_notifications_user_id    ON ntf_notifications (user_id);
CREATE INDEX IF NOT EXISTS ix_ntf_notifications_created_at ON ntf_notifications (created_at);

CREATE TABLE IF NOT EXISTS ntf_deliveries (
    id               VARCHAR(36)  PRIMARY KEY,
    notification_id  VARCHAR(36)  NOT NULL REFERENCES ntf_notifications (id),
    channel          VARCHAR(24)  NOT NULL,             -- in_app | push_simulated | sms_simulated
    status           VARCHAR(12)  NOT NULL DEFAULT 'pending',  -- pending | sent | failed | suppressed
    rendered_text    VARCHAR(400),                      -- what the (simulated) channel shows
    attempts         INTEGER      NOT NULL DEFAULT 0,
    last_error       VARCHAR(200),
    simulated        BOOLEAN      NOT NULL DEFAULT TRUE,
    sent_at          TIMESTAMP,
    updated_at       TIMESTAMP    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ntf_deliveries_notification_id ON ntf_deliveries (notification_id);
CREATE INDEX IF NOT EXISTS ix_ntf_deliveries_status          ON ntf_deliveries (status);

CREATE TABLE IF NOT EXISTS ntf_idempotency_keys (
    id            VARCHAR(36)  PRIMARY KEY,
    user_id       VARCHAR(64)  NOT NULL,
    scope         VARCHAR(48)  NOT NULL,
    key           VARCHAR(128) NOT NULL,
    request_hash  VARCHAR(64)  NOT NULL,
    response      JSON         NOT NULL,
    created_at    TIMESTAMP    NOT NULL,
    CONSTRAINT uq_ntf_idempotency UNIQUE (user_id, scope, key)
);

-- ---------------------------------------------------------------- security
CREATE TABLE IF NOT EXISTS ntf_risk_assessments (
    id                  VARCHAR(36)  PRIMARY KEY,
    user_id             VARCHAR(64)  NOT NULL,
    txn_id              VARCHAR(128) NOT NULL,
    source_event_id     VARCHAR(128) NOT NULL,
    risk_score          INTEGER      NOT NULL,
    risk_level          VARCHAR(8)   NOT NULL,          -- none | low | medium | high
    reasons             JSON         NOT NULL,
    checks              JSON         NOT NULL,
    recommended_action  VARCHAR(48)  NOT NULL,
    rule_version        VARCHAR(32)  NOT NULL,
    user_feedback       VARCHAR(16),                    -- recognized | not_recognized
    feedback_at         TIMESTAMP,
    simulated           BOOLEAN      NOT NULL DEFAULT TRUE,
    assessed_at         TIMESTAMP    NOT NULL,
    CONSTRAINT uq_ntf_risk_user_txn UNIQUE (user_id, txn_id)
);
CREATE INDEX IF NOT EXISTS ix_ntf_risk_assessments_user_id ON ntf_risk_assessments (user_id);

CREATE TABLE IF NOT EXISTS ntf_security_baseline (
    id          VARCHAR(36) PRIMARY KEY,
    user_id     VARCHAR(64) NOT NULL,
    signal      VARCHAR(16) NOT NULL,                   -- device | region
    value_hash  VARCHAR(64) NOT NULL,
    first_seen  TIMESTAMP   NOT NULL,
    last_seen   TIMESTAMP   NOT NULL,
    CONSTRAINT uq_ntf_baseline UNIQUE (user_id, signal, value_hash)
);
CREATE INDEX IF NOT EXISTS ix_ntf_security_baseline_user_id ON ntf_security_baseline (user_id);

CREATE TABLE IF NOT EXISTS ntf_fraud_reports (
    id                VARCHAR(36)  PRIMARY KEY,
    reference         VARCHAR(16)  NOT NULL UNIQUE,
    user_id           VARCHAR(64)  NOT NULL,
    txn_id            VARCHAR(128),
    assessment_id     VARCHAR(36),
    reason            VARCHAR(32)  NOT NULL,
    description       VARCHAR(500),
    freeze_requested  BOOLEAN      NOT NULL DEFAULT FALSE,
    status            VARCHAR(16)  NOT NULL DEFAULT 'submitted',
    simulated         BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMP    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ntf_fraud_reports_user_id ON ntf_fraud_reports (user_id);

CREATE TABLE IF NOT EXISTS ntf_trusted_contacts (
    id            VARCHAR(36) PRIMARY KEY,
    user_id       VARCHAR(64) NOT NULL,
    display_name  VARCHAR(60) NOT NULL,
    phone         VARCHAR(20) NOT NULL,
    user_alias    VARCHAR(40) NOT NULL,
    language      VARCHAR(2)  NOT NULL DEFAULT 'fr',
    events        JSON        NOT NULL,
    active        BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ntf_trusted_contacts_user_id ON ntf_trusted_contacts (user_id);

CREATE TABLE IF NOT EXISTS ntf_trusted_contact_alerts (
    id             VARCHAR(36)  PRIMARY KEY,
    contact_id     VARCHAR(36)  NOT NULL REFERENCES ntf_trusted_contacts (id),
    user_id        VARCHAR(64)  NOT NULL,
    source_key     VARCHAR(80)  NOT NULL,               -- risk:<id> | report:<id>
    channel        VARCHAR(24)  NOT NULL DEFAULT 'sms_simulated',
    status         VARCHAR(12)  NOT NULL DEFAULT 'sent',
    rendered_text  VARCHAR(400) NOT NULL,
    simulated      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMP    NOT NULL,
    CONSTRAINT uq_ntf_contact_alert UNIQUE (contact_id, source_key)
);
CREATE INDEX IF NOT EXISTS ix_ntf_trusted_contact_alerts_contact_id ON ntf_trusted_contact_alerts (contact_id);
CREATE INDEX IF NOT EXISTS ix_ntf_trusted_contact_alerts_user_id    ON ntf_trusted_contact_alerts (user_id);

-- User-visible activity log: minimal details, never amounts / phones / free text
CREATE TABLE IF NOT EXISTS ntf_audit_events (
    id           VARCHAR(36)  PRIMARY KEY,
    user_id      VARCHAR(64)  NOT NULL,
    actor        VARCHAR(16)  NOT NULL,                 -- user | system
    action       VARCHAR(64)  NOT NULL,
    object_type  VARCHAR(32)  NOT NULL,
    object_id    VARCHAR(128),
    outcome      VARCHAR(16)  NOT NULL DEFAULT 'ok',
    details      JSON         NOT NULL,
    created_at   TIMESTAMP    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ntf_audit_events_user_id    ON ntf_audit_events (user_id);
CREATE INDEX IF NOT EXISTS ix_ntf_audit_events_created_at ON ntf_audit_events (created_at);

COMMIT;
