-- Which Fineract client and savings account belong to which FINFORALL user.
-- Ids only: balances and transactions stay in Fineract (CLAUDE.md §2).
CREATE TABLE user_account_map (
    user_id               text        PRIMARY KEY,
    fineract_client_id    bigint      NOT NULL,
    fineract_savings_id   bigint      NOT NULL,
    created_at            timestamptz NOT NULL DEFAULT now()
);
