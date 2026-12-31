-- Where Dotty keeps the cook graphs of the investigations.
-- Everything between the two lines comes from dotty.postgres.schema_sql("dotty"),
-- version 0.2.0: a test compares them. Dotty never creates its tables itself.
-- Content is encrypted with the data key of the twin. "owner" is the twin id.
-- ---------------------------------------------------------------------------
-- Tables of Dotty, version 1. Contents are JSON or Parquet, encrypted with a cipher.
CREATE SCHEMA IF NOT EXISTS "dotty";

CREATE TABLE "dotty".schema_version (version integer PRIMARY KEY);

-- "id" and "owner" are stable: other tables can refer to them. Deleting a row
-- deletes everything of this cook graph.
CREATE TABLE "dotty".cooks (
    id uuid PRIMARY KEY,
    owner text,
    revision bigint NOT NULL DEFAULT 0,
    lease_token uuid,
    lease_expires_at timestamptz,
    graph bytea NOT NULL
);
CREATE INDEX cooks_owner ON "dotty".cooks (owner);

CREATE TABLE "dotty".records (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    cook_id text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, cook_id)
);
CREATE TABLE "dotty".cache (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    cook_key text NOT NULL,
    cook_id text NOT NULL,
    PRIMARY KEY (cook, cook_key)
);
CREATE TABLE "dotty".started (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    cook_key text NOT NULL,
    cook_id text NOT NULL,
    PRIMARY KEY (cook, cook_key)
);
CREATE TABLE "dotty".insertions (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    cook_key text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, cook_key)
);
CREATE TABLE "dotty".logs (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    cook_id text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, cook_id)
);
CREATE TABLE "dotty".messages (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    name text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, name)
);
CREATE TABLE "dotty".large_values (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    name text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, name)
);
CREATE TABLE "dotty".runs (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    run_id text NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, run_id)
);
-- One row holds the events that were written together.
CREATE TABLE "dotty".events (
    cook uuid NOT NULL REFERENCES "dotty".cooks ON DELETE CASCADE,
    run_id text NOT NULL,
    first_seq bigint NOT NULL,
    last_seq bigint NOT NULL,
    data bytea NOT NULL,
    PRIMARY KEY (cook, run_id, first_seq)
);

INSERT INTO "dotty".schema_version VALUES (1);
-- ---------------------------------------------------------------------------

-- The app may run as a role that owns nothing (docs/deployment.md).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'corpus_app') THEN
        GRANT USAGE ON SCHEMA dotty TO corpus_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA dotty
            TO corpus_app;
    END IF;
END
$$;
