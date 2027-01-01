-- Security events of the accounts, to understand an intrusion. What happened, when,
-- from which address and device are encrypted: compared with files or records, readable
-- times could tell whose they are. Only the month is readable, to delete old events.

CREATE TABLE identity.security_events (
    id UUID PRIMARY KEY,
    position BIGINT GENERATED ALWAYS AS IDENTITY,   -- order of arrival
    account_id UUID REFERENCES identity.accounts (id) ON DELETE CASCADE,
                                          -- null: an account was deleted, not whose
    month DATE NOT NULL,                  -- its first day, in UTC
    once BYTEA UNIQUE,                    -- keyed hash of session and kind, if the
                                          -- event is kept once per session
    key_version INTEGER NOT NULL,
    sealed BYTEA NOT NULL                 -- AES-256-GCM
);
CREATE INDEX security_events_account ON identity.security_events (account_id, position);
CREATE INDEX security_events_month ON identity.security_events (month);

-- Events are added, then deleted by age or with their account, never changed. The only
-- update allowed is a rotation of the master key.
CREATE FUNCTION identity.refuse_event_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.key_version = OLD.key_version
        OR (NEW.id, NEW.position, NEW.account_id, NEW.month, NEW.once)
            IS DISTINCT FROM
            (OLD.id, OLD.position, OLD.account_id, OLD.month, OLD.once)
    THEN
        RAISE EXCEPTION 'security events cannot be changed';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER security_events_unchanged BEFORE UPDATE ON identity.security_events
    FOR EACH ROW EXECUTE FUNCTION identity.refuse_event_change();
