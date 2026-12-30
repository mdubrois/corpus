-- Tokens used by the AI in a month, to show them to the user. The API key and the
-- spending limit are inside identity.accounts.sealed (encrypted).

CREATE TABLE identity.ai_usage (
    account_id UUID NOT NULL REFERENCES identity.accounts (id) ON DELETE CASCADE,
    month DATE NOT NULL,                  -- its first day, in UTC
    input_tokens BIGINT NOT NULL,
    output_tokens BIGINT NOT NULL,
    PRIMARY KEY (account_id, month)
);
