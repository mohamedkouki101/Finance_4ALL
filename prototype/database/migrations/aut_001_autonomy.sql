-- FINFORALL · Dimensions 5-6 (AUTONOMY): financial education + impact and autonomy
-- Owner module: backend/product_services/autonomy (must match autonomy/models.py)
-- Learning and assessment records only. No balances, transactions, goals or ledger copy.
-- Timestamps are UTC stored WITHOUT time zone. No foreign keys to other teams' tables.

BEGIN;

CREATE TABLE IF NOT EXISTS aut_learner_profiles (
    user_id           VARCHAR(64) PRIMARY KEY,
    language          VARCHAR(2)  NOT NULL DEFAULT 'fr',      -- fr | ar | tn (Derja, experimental)
    onboarding_state  VARCHAR(24) NOT NULL DEFAULT 'new',
    created_at        TIMESTAMP   NOT NULL,
    updated_at        TIMESTAMP   NOT NULL
);

CREATE TABLE IF NOT EXISTS aut_consents (
    id            VARCHAR(36) PRIMARY KEY,
    user_id       VARCHAR(64) NOT NULL,
    scope         VARCHAR(64) NOT NULL,
    granted       BOOLEAN     NOT NULL DEFAULT TRUE,
    granted_at    TIMESTAMP,
    withdrawn_at  TIMESTAMP,
    created_at    TIMESTAMP   NOT NULL,
    CONSTRAINT uq_aut_consent_user_scope UNIQUE (user_id, scope)
);
CREATE INDEX IF NOT EXISTS ix_aut_consents_user_id ON aut_consents (user_id);

CREATE TABLE IF NOT EXISTS aut_attempts (
    id               VARCHAR(36)  PRIMARY KEY,
    user_id          VARCHAR(64)  NOT NULL,
    kind             VARCHAR(16)  NOT NULL,                  -- lesson_check | assessment | simulation
    content_id       VARCHAR(64)  NOT NULL,
    content_version  INTEGER      NOT NULL DEFAULT 1,
    assessment_form  VARCHAR(16),
    status           VARCHAR(12)  NOT NULL DEFAULT 'open',   -- open | submitted
    assisted         BOOLEAN      NOT NULL DEFAULT FALSE,
    hints_used       INTEGER      NOT NULL DEFAULT 0,
    idempotency_key  VARCHAR(128),
    request_hash     VARCHAR(64),
    result           JSON,
    started_at       TIMESTAMP    NOT NULL,
    submitted_at     TIMESTAMP,
    CONSTRAINT uq_aut_attempt_idem UNIQUE (user_id, kind, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_aut_attempts_user_id ON aut_attempts (user_id);

CREATE TABLE IF NOT EXISTS aut_attempt_responses (
    id              VARCHAR(36) PRIMARY KEY,
    attempt_id      VARCHAR(36) NOT NULL REFERENCES aut_attempts (id) ON DELETE CASCADE,
    user_id         VARCHAR(64) NOT NULL,
    item_id         VARCHAR(64) NOT NULL,
    concept_id      VARCHAR(64),
    answer          JSON        NOT NULL,
    correct         BOOLEAN,
    score           FLOAT       NOT NULL DEFAULT 0,
    rubric_version  VARCHAR(32) NOT NULL,
    created_at      TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_attempt_responses_attempt_id ON aut_attempt_responses (attempt_id);
CREATE INDEX IF NOT EXISTS ix_aut_attempt_responses_user_id    ON aut_attempt_responses (user_id);

CREATE TABLE IF NOT EXISTS aut_simulation_sessions (
    id              VARCHAR(36) PRIMARY KEY,
    attempt_id      VARCHAR(36) NOT NULL UNIQUE REFERENCES aut_attempts (id) ON DELETE CASCADE,
    user_id         VARCHAR(64) NOT NULL,
    scenario_id     VARCHAR(64) NOT NULL,
    is_transfer     BOOLEAN     NOT NULL DEFAULT FALSE,
    inputs          JSON        NOT NULL,                    -- {name: {value, origin, source, as_of}}
    decisions       JSON,
    outputs         JSON,
    engine          VARCHAR(32) NOT NULL,
    engine_version  VARCHAR(32) NOT NULL,
    created_at      TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_simulation_sessions_user_id ON aut_simulation_sessions (user_id);

CREATE TABLE IF NOT EXISTS aut_capability_evidence (
    id            VARCHAR(36) PRIMARY KEY,                   -- append-only
    user_id       VARCHAR(64) NOT NULL,
    dimension     VARCHAR(32) NOT NULL,
    layer         VARCHAR(16) NOT NULL,                      -- knowledge | application | transfer
    passed        BOOLEAN     NOT NULL,
    score         FLOAT       NOT NULL,
    independent   BOOLEAN     NOT NULL,
    hints_used    INTEGER     NOT NULL DEFAULT 0,
    attempt_id    VARCHAR(36) NOT NULL REFERENCES aut_attempts (id) ON DELETE CASCADE,
    content_id    VARCHAR(64) NOT NULL,
    rule_version  VARCHAR(32) NOT NULL,
    created_at    TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_capability_evidence_user_id    ON aut_capability_evidence (user_id);
CREATE INDEX IF NOT EXISTS ix_aut_capability_evidence_attempt_id ON aut_capability_evidence (attempt_id);

CREATE TABLE IF NOT EXISTS aut_capability_stage_history (
    id            VARCHAR(36) PRIMARY KEY,                   -- append-only
    user_id       VARCHAR(64) NOT NULL,
    dimension     VARCHAR(32) NOT NULL,
    from_stage    VARCHAR(12) NOT NULL,
    to_stage      VARCHAR(12) NOT NULL,
    rule_version  VARCHAR(32) NOT NULL,
    evidence_ids  JSON        NOT NULL,
    changed_at    TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_capability_stage_history_user_id ON aut_capability_stage_history (user_id);

CREATE TABLE IF NOT EXISTS aut_recommendations (
    id                    VARCHAR(36) PRIMARY KEY,
    user_id               VARCHAR(64) NOT NULL,
    kind                  VARCHAR(24) NOT NULL,
    target_id             VARCHAR(64) NOT NULL,
    reason_code           VARCHAR(40) NOT NULL,
    dimension             VARCHAR(32),
    trigger_evidence_ids  JSON        NOT NULL,
    status                VARCHAR(12) NOT NULL DEFAULT 'open', -- open | dismissed | snoozed | done | expired
    snoozed_until         TIMESTAMP,
    rule_version          VARCHAR(32) NOT NULL,
    created_at            TIMESTAMP   NOT NULL,
    updated_at            TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_recommendations_user_id ON aut_recommendations (user_id);

CREATE TABLE IF NOT EXISTS aut_mentor_interactions (
    id             VARCHAR(36) PRIMARY KEY,                  -- no message text is ever stored
    user_id        VARCHAR(64) NOT NULL,
    mode           VARCHAR(12) NOT NULL,
    outcome        VARCHAR(16) NOT NULL,
    used_llm       BOOLEAN     NOT NULL DEFAULT FALSE,
    tool_calls     JSON        NOT NULL,
    simulation_id  VARCHAR(36),
    created_at     TIMESTAMP   NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_mentor_interactions_user_id ON aut_mentor_interactions (user_id);

COMMIT;
