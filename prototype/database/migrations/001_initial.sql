-- FINFORALL app data (derived data only). Fineract owns accounts, balances and transactions:
-- no balance is ever stored here (CLAUDE.md §2).

CREATE TABLE consents (
    user_id       text        NOT NULL,       -- from auth, never from the client
    purpose       text        NOT NULL CHECK (purpose IN ('insurance_personalization', 'cashflow_headsup')),
    granted       boolean     NOT NULL,
    granted_at    timestamptz NULL,
    withdrawn_at  timestamptz NULL,
    PRIMARY KEY (user_id, purpose)
);

-- Provenance of every suggestion shown (spec §4b).
CREATE TABLE insurance_suggestions (
    id              bigserial   PRIMARY KEY,
    user_id         text        NOT NULL,
    product_type    text        NOT NULL,
    rule_id         text        NOT NULL,
    rule_version    text        NOT NULL,
    signal_count    integer     NOT NULL,
    period_days     integer     NOT NULL,
    source_txn_ids  text[]      NOT NULL,
    created_at      timestamptz NOT NULL,
    simulated       boolean     NOT NULL DEFAULT true
);
CREATE INDEX insurance_suggestions_user ON insurance_suggestions (user_id);

-- One current answer per user and card (spec §4d).
CREATE TABLE insurance_feedback (
    user_id       text NOT NULL,
    product_type  text NOT NULL,
    value         text NOT NULL CHECK (value IN ('useful', 'not_for_me')),
    given_on      date NOT NULL,
    PRIMARY KEY (user_id, product_type)
);

-- Retryable writes: the same (user, Idempotency-Key) never runs twice.
CREATE TABLE idempotency_keys (
    user_id      text        NOT NULL,
    key          text        NOT NULL,
    fingerprint  text        NOT NULL,
    result       jsonb       NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, key)
);
