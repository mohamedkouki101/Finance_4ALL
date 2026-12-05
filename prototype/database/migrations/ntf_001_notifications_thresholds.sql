-- FINFORALL · Dimension 4 (Quality & safety): notifications + user-set spending thresholds
-- Owner module: backend/product-services/notifications (must match notifications/models.py)
-- Derived/app data only. No balances, no ledger copy: Fineract stays the source of truth.
-- Timestamps are UTC stored WITHOUT time zone. Amounts are integer millimes (1 DT = 1000).

BEGIN;

CREATE TABLE IF NOT EXISTS ntf_event_inbox (
    event_id      VARCHAR(128) PRIMARY KEY,           -- idempotency key
    user_id       VARCHAR(64)  NOT NULL,
    payload       JSON         NOT NULL,
    status        VARCHAR(16)  NOT NULL DEFAULT 'received',  -- received | processed | failed
    attempts      INTEGER      NOT NULL DEFAULT 0,
    last_error    VARCHAR(200),
    received_at   TIMESTAMP    NOT NULL,
    processed_at  TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_ntf_event_inbox_user_id ON ntf_event_inbox (user_id);
CREATE INDEX IF NOT EXISTS ix_ntf_event_inbox_status  ON ntf_event_inbox (status);

CREATE TABLE IF NOT EXISTS ntf_observed_spending (
    id                 VARCHAR(36)  PRIMARY KEY,
    user_id            VARCHAR(64)  NOT NULL,
    txn_id             VARCHAR(128) NOT NULL,          -- Fineract transaction id (provenance)
    amount_millimes    BIGINT       NOT NULL,
    category           VARCHAR(40),
    occurred_at        TIMESTAMP    NOT NULL,
    reversed           BOOLEAN      NOT NULL DEFAULT FALSE,
    source_event_id    VARCHAR(128) NOT NULL,
    reversal_event_id  VARCHAR(128),
    simulated          BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMP    NOT NULL,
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
    user_id               VARCHAR(64) PRIMARY KEY,
    language              VARCHAR(2)  NOT NULL DEFAULT 'fr',
    transaction_receipts  BOOLEAN     NOT NULL DEFAULT TRUE,
    threshold_alerts      BOOLEAN     NOT NULL DEFAULT TRUE,
    push_simulated        BOOLEAN     NOT NULL DEFAULT TRUE,
    sms_simulated         BOOLEAN     NOT NULL DEFAULT FALSE,
    updated_at            TIMESTAMP   NOT NULL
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
    id               VARCHAR(36) PRIMARY KEY,
    notification_id  VARCHAR(36) NOT NULL REFERENCES ntf_notifications (id),
    channel          VARCHAR(24) NOT NULL,              -- in_app | push_simulated | sms_simulated
    status           VARCHAR(12) NOT NULL DEFAULT 'pending',  -- pending | sent | failed
    attempts         INTEGER     NOT NULL DEFAULT 0,
    last_error       VARCHAR(200),
    simulated        BOOLEAN     NOT NULL DEFAULT TRUE,
    sent_at          TIMESTAMP,
    updated_at       TIMESTAMP   NOT NULL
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

COMMIT;
