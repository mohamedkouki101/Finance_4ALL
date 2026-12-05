-- AUTONOMY "Season in the Lab": season runs, predictions, confidence self-checks, the vision's five dimensions.
-- Owner: autonomy module. Seasons are fictional; nothing here is a balance or a transaction.
-- Timestamps are naive UTC. Apply after aut_002_autonomy_complete.sql.
-- The demo SQLite file is simply recreated (init_db); this file is for Postgres.
BEGIN;

CREATE TABLE IF NOT EXISTS aut_season_runs (
    id               VARCHAR(36)  PRIMARY KEY,
    attempt_id       VARCHAR(36)  NOT NULL UNIQUE REFERENCES aut_attempts (id) ON DELETE CASCADE,
    user_id          VARCHAR(64)  NOT NULL,
    season_id        VARCHAR(64)  NOT NULL,
    season_version   INTEGER      NOT NULL,
    independent      BOOLEAN      NOT NULL DEFAULT FALSE,
    decisions        JSON         NOT NULL,                  -- [{option_id, set_aside (millimes), assisted}]
    states           JSON         NOT NULL,                  -- season engine month states
    months_played    INTEGER      NOT NULL DEFAULT 0,
    status           VARCHAR(12)  NOT NULL DEFAULT 'in_progress', -- in_progress | completed
    assisted_months  JSON         NOT NULL,
    hints_by_month   JSON         NOT NULL,
    month_keys       JSON         NOT NULL,                  -- Idempotency-Key per played month
    engine_version   VARCHAR(32)  NOT NULL,
    created_at       TIMESTAMP    NOT NULL,
    completed_at     TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_aut_season_runs_user_id ON aut_season_runs (user_id);

CREATE TABLE IF NOT EXISTS aut_predictions (
    id          VARCHAR(36)  PRIMARY KEY,                    -- "predict, then run" answers (learning data)
    user_id     VARCHAR(64)  NOT NULL,
    attempt_id  VARCHAR(36)  NOT NULL REFERENCES aut_attempts (id) ON DELETE CASCADE,
    run_id      VARCHAR(36),
    month       INTEGER,                                     -- season checkpoint month, NULL for a scenario
    content_id  VARCHAR(64)  NOT NULL,
    kind        VARCHAR(32)  NOT NULL,
    decision    JSON         NOT NULL,                       -- the decision the answer is locked to
    answer      JSON         NOT NULL,
    expected    JSON         NOT NULL,
    correct     BOOLEAN      NOT NULL,
    created_at  TIMESTAMP    NOT NULL,
    CONSTRAINT uq_aut_prediction_month UNIQUE (attempt_id, month)
);
CREATE INDEX IF NOT EXISTS ix_aut_predictions_user_id ON aut_predictions (user_id);
CREATE INDEX IF NOT EXISTS ix_aut_predictions_attempt_id ON aut_predictions (attempt_id);

CREATE TABLE IF NOT EXISTS aut_self_checks (
    id          VARCHAR(36)  PRIMARY KEY,                    -- self-reported, not a validated scale
    user_id     VARCHAR(64)  NOT NULL,
    answers     JSON         NOT NULL,                       -- {statement_key: 1..5}
    created_at  TIMESTAMP    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_aut_self_checks_user_id ON aut_self_checks (user_id);

-- reco-v3: the "why" names what was observed (e.g. which months), in fr and ar.
ALTER TABLE aut_recommendations ADD COLUMN IF NOT EXISTS detail JSON;

-- Dimension ids renamed to the vision's five:
-- awareness -> knowledge, risk_management -> risk_awareness, independent_judgment -> confidence_independence.
UPDATE aut_capability_evidence SET dimension = CASE dimension
    WHEN 'awareness' THEN 'knowledge' WHEN 'risk_management' THEN 'risk_awareness'
    WHEN 'independent_judgment' THEN 'confidence_independence' ELSE dimension END;
UPDATE aut_capability_stage_history SET dimension = CASE dimension
    WHEN 'awareness' THEN 'knowledge' WHEN 'risk_management' THEN 'risk_awareness'
    WHEN 'independent_judgment' THEN 'confidence_independence' ELSE dimension END;
UPDATE aut_recommendations SET dimension = CASE dimension
    WHEN 'awareness' THEN 'knowledge' WHEN 'risk_management' THEN 'risk_awareness'
    WHEN 'independent_judgment' THEN 'confidence_independence' ELSE dimension END
    WHERE dimension IS NOT NULL;
-- by_dimension keys inside assessment results ("risk_management" first: no id contains another's quoted form).
UPDATE aut_attempts SET result = replace(replace(replace(result::text,
    '"risk_management"', '"risk_awareness"'),
    '"independent_judgment"', '"confidence_independence"'),
    '"awareness"', '"knowledge"')::json
    WHERE result IS NOT NULL;

-- Content v2 removed two scenarios and renamed the lessons as golden rules. History rows are kept (the report
-- and the mentor skip unknown content ids); open next steps that point at removed or renamed content expire.
-- Lesson id map: budget_irregular_income -> rule_pay_yourself, saving_goals -> rule_plan_big_moments,
-- credit_cost_and_scams -> rule_never_share_code, interest_basics -> rule_total_not_monthly,
-- debt_management -> rule_help_safely, emergency_fund -> rule_small_reserve,
-- protect_my_account -> rule_check_before_acting, financial_planning -> rule_two_pockets,
-- understanding_my_spending -> rule_wait_48h.
UPDATE aut_recommendations SET status = 'expired'
    WHERE status IN ('open', 'snoozed', 'dismissed')
      AND target_id IN ('purchase_phone', 'phone_seller_offer_transfer', 'budget_irregular_income', 'saving_goals',
                        'credit_cost_and_scams', 'interest_basics', 'debt_management', 'emergency_fund',
                        'protect_my_account', 'financial_planning', 'understanding_my_spending');

COMMIT;
