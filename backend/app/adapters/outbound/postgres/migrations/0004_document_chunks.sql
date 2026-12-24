-- Chunks of the documents, to search them by meaning. The positions in the text and the
-- vector are inside the encrypted blob: a vector tells much of the text it comes from.

CREATE TABLE health.document_chunks (
    id UUID PRIMARY KEY,
    twin_id UUID NOT NULL REFERENCES health.twins (id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES health.records (id) ON DELETE CASCADE,
    blob BYTEA NOT NULL
);

CREATE INDEX document_chunks_twin ON health.document_chunks (twin_id);
CREATE INDEX document_chunks_document ON health.document_chunks (document_id);
