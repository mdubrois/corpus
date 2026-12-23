-- Connection to the user's calendar: token and sync state, one row per twin.
-- Which service it is and when it was synced are inside the encrypted blob.

CREATE TABLE health.calendars (
    twin_id UUID PRIMARY KEY REFERENCES health.twins (id) ON DELETE CASCADE,
    blob BYTEA NOT NULL
);
