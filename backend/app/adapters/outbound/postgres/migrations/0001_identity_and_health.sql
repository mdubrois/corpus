-- Identity and health data live in separate schemas with no foreign key between them.
-- The only link, the twin id, is inside identity.accounts.sealed (encrypted).

CREATE SCHEMA identity;
CREATE SCHEMA health;
CREATE SCHEMA ops;

CREATE TABLE identity.accounts (
    id UUID PRIMARY KEY,
    subject_hash BYTEA NOT NULL UNIQUE,   -- keyed hash of the Google subject
    key_version INTEGER NOT NULL,
    sealed BYTEA NOT NULL                 -- name, email and twin id, AES-256-GCM
);

CREATE TABLE identity.sessions (
    token_hash BYTEA PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES identity.accounts (id) ON DELETE CASCADE,
    signed_in_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX sessions_account ON identity.sessions (account_id);
CREATE INDEX sessions_expiry ON identity.sessions (expires_at);

CREATE TABLE identity.consents (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES identity.accounts (id) ON DELETE CASCADE,
    purpose TEXT NOT NULL,
    granted BOOLEAN NOT NULL,
    text_version TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX consents_account ON identity.consents (account_id);

CREATE TABLE identity.export_tickets (
    ticket_hash BYTEA PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES identity.accounts (id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE health.twins (
    id UUID PRIMARY KEY,
    key_version INTEGER NOT NULL,
    wrapped_key BYTEA NOT NULL            -- data key, wrapped by the master key
);

CREATE TABLE health.records (
    id UUID PRIMARY KEY,
    twin_id UUID NOT NULL REFERENCES health.twins (id) ON DELETE CASCADE,
    blob BYTEA NOT NULL                   -- the whole record, kind and date included
);
CREATE INDEX records_twin ON health.records (twin_id);

CREATE TABLE ops.rate_limits (
    key BYTEA NOT NULL,                   -- keyed hash of an IP address or account id
    window_seconds INTEGER NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    hits INTEGER NOT NULL,
    PRIMARY KEY (key, window_seconds, window_start)
);
CREATE INDEX rate_limits_start ON ops.rate_limits (window_start);
