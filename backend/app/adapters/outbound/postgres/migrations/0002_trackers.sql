-- Connections to trackers (Garmin first): API keys and sync state, one row per twin.
-- Which source, which key and when it was synced are all inside the encrypted blob.

CREATE TABLE health.trackers (
    twin_id UUID PRIMARY KEY REFERENCES health.twins (id) ON DELETE CASCADE,
    blob BYTEA NOT NULL
);
