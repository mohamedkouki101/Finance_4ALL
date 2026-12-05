-- FinALL · Dimension 1 (Access): USSD channel (SIMULATED, no telecom operator)
-- Owner module: backend/ussd (must match ussd/models.py)
-- Channel state only. No balance (Fineract stays the source of truth), no clear PIN, no raw USSD `text`.
-- Timestamps are UTC stored WITHOUT time zone. Amounts are integer millimes (1 DT = 1000).

BEGIN;

-- phone -> user + wallet account reference, PIN hash (scrypt, per-row salt + server pepper), lockout, self-block
CREATE TABLE IF NOT EXISTS ussd_phone_links (
    phone_e164            VARCHAR(16)  PRIMARY KEY,
    user_id               VARCHAR(64)  NOT NULL,
    account_ref           VARCHAR(64)  NOT NULL,          -- resolved by the backend (ledger adapter)
    display_name          VARCHAR(24)  NOT NULL,          -- chosen by the user, shown to senders
    status                VARCHAR(10)  NOT NULL,          -- pending | active | disabled
    pin_hash              VARCHAR(64),
    pin_salt              VARCHAR(32),
    failed_pin_attempts   INTEGER      NOT NULL DEFAULT 0,
    locked_until          TIMESTAMP WITHOUT TIME ZONE,
    transfers_blocked     BOOLEAN      NOT NULL DEFAULT FALSE,
    language              VARCHAR(2),                     -- fr | ar, chosen on USSD (else app language)
    activation_hash       VARCHAR(64),                    -- HMAC of the one-time activation code
    activation_expires_at TIMESTAMP WITHOUT TIME ZONE,
    activation_attempts   INTEGER      NOT NULL DEFAULT 0,
    synthetic             BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at            TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at            TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ussd_phone_links_user_id ON ussd_phone_links (user_id);

-- TTL bookkeeping per aggregator session
CREATE TABLE IF NOT EXISTS ussd_sessions (
    session_id    VARCHAR(128) PRIMARY KEY,
    phone_e164    VARCHAR(16)  NOT NULL,
    started_at    TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    last_seen_at  TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    "offset"      INTEGER      NOT NULL DEFAULT 0,        -- inputs ignored after a TTL restart
    flow          VARCHAR(10)  NOT NULL DEFAULT 'menu'    -- menu | activation
);

-- verdict of each PIN / activation-code entry, so an aggregator retry never counts twice
CREATE TABLE IF NOT EXISTS ussd_step_checks (
    id             SERIAL       PRIMARY KEY,
    session_id     VARCHAR(128) NOT NULL,
    position       INTEGER      NOT NULL,
    kind           VARCHAR(12)  NOT NULL,                 -- pin | activation
    verdict        VARCHAR(8)   NOT NULL,                 -- ok | wrong | locked
    attempts_left  INTEGER      NOT NULL DEFAULT 0,
    created_at     TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    CONSTRAINT uq_ussd_step UNIQUE (session_id, position)
);

-- one row per transfer, with provenance
CREATE TABLE IF NOT EXISTS ussd_receipts (
    id                 SERIAL       PRIMARY KEY,
    reference          VARCHAR(16)  UNIQUE,               -- FF-1001 ...
    idem_key           VARCHAR(64)  NOT NULL UNIQUE,      -- sha256(session|phone|step|recipient|amount), never the PIN
    session_id         VARCHAR(128) NOT NULL,
    sender_user_id     VARCHAR(64)  NOT NULL,
    recipient_user_id  VARCHAR(64)  NOT NULL,
    sender_label       VARCHAR(24)  NOT NULL,
    recipient_label    VARCHAR(24)  NOT NULL,
    amount_millimes    BIGINT       NOT NULL,
    currency           VARCHAR(3)   NOT NULL DEFAULT 'TND',
    ledger_txn_id      VARCHAR(64)  NOT NULL,             -- id returned by the ledger
    ledger_kind        VARCHAR(16)  NOT NULL,             -- simulated | fineract
    channel            VARCHAR(8)   NOT NULL DEFAULT 'ussd',
    rule_version       VARCHAR(16)  NOT NULL,
    simulated          BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ussd_receipts_sender_day ON ussd_receipts (sender_user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ussd_receipts_recipient ON ussd_receipts (recipient_user_id, created_at);

-- security-relevant channel events, visible to the user (no PIN, no text)
CREATE TABLE IF NOT EXISTS ussd_audit (
    id            SERIAL       PRIMARY KEY,
    user_id       VARCHAR(64),
    phone_masked  VARCHAR(20)  NOT NULL,
    action        VARCHAR(32)  NOT NULL,
    details       JSON         NOT NULL,
    created_at    TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ussd_audit_user ON ussd_audit (user_id, created_at);

COMMIT;
