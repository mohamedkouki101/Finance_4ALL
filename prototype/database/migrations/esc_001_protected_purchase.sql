-- Dimension 2: protected purchase (escrow). SIMULATED holds only: no balance, no money.
-- Codes (invite / handover) are derived with HMAC(ESCROW_CODE_SECRET) and never stored.
-- Generated from the SQLAlchemy models (prefix esc_). Idempotent: safe to run twice.
-- No foreign keys to other teams' tables.
-- Column defaults are set by the application (SQLAlchemy), as in the dimension 4 migration.

CREATE TABLE IF NOT EXISTS esc_idempotency (
    id SERIAL NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    scope VARCHAR(64) NOT NULL,
    key VARCHAR(128) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    response JSON NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_esc_idem UNIQUE (user_id, scope, key)
);

CREATE TABLE IF NOT EXISTS esc_orders (
    id VARCHAR(32) NOT NULL,
    reference VARCHAR(16) NOT NULL,
    creator_role VARCHAR(8) NOT NULL,
    seller_id VARCHAR(64),
    buyer_id VARCHAR(64),
    seller_label VARCHAR(60) NOT NULL,
    title VARCHAR(120) NOT NULL,
    description VARCHAR(500),
    amount_millimes BIGINT NOT NULL,
    currency VARCHAR(3) NOT NULL,
    state VARCHAR(12) NOT NULL,
    version INTEGER NOT NULL,
    delivery_days INTEGER NOT NULL,
    fund_deadline TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    delivery_deadline TIMESTAMP WITHOUT TIME ZONE,
    confirm_deadline TIMESTAMP WITHOUT TIME ZONE,
    hold_reference VARCHAR(40),
    settlement_reference VARCHAR(40),
    dispute_reason VARCHAR(32),
    dispute_note VARCHAR(500),
    join_failed_attempts INTEGER NOT NULL,
    handover_failed_attempts INTEGER NOT NULL,
    simulated BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (reference)
);

CREATE INDEX IF NOT EXISTS ix_esc_orders_buyer_id ON esc_orders (buyer_id);

CREATE INDEX IF NOT EXISTS ix_esc_orders_seller_id ON esc_orders (seller_id);

CREATE INDEX IF NOT EXISTS ix_esc_orders_state ON esc_orders (state);

CREATE TABLE IF NOT EXISTS esc_events (
    id SERIAL NOT NULL,
    escrow_id VARCHAR(32) NOT NULL,
    seq INTEGER NOT NULL,
    action VARCHAR(20) NOT NULL,
    from_state VARCHAR(12),
    to_state VARCHAR(12) NOT NULL,
    actor_role VARCHAR(10) NOT NULL,
    actor_id VARCHAR(64),
    note VARCHAR(300),
    rule_version VARCHAR(16) NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_esc_event_seq UNIQUE (escrow_id, seq),
    FOREIGN KEY(escrow_id) REFERENCES esc_orders (id)
);

CREATE INDEX IF NOT EXISTS ix_esc_events_escrow_id ON esc_events (escrow_id);
