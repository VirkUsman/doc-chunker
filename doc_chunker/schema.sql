CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id           bigserial PRIMARY KEY,
    doc_id       text    NOT NULL,
    strategy     text    NOT NULL,
    idx          integer NOT NULL,
    heading_path text    NOT NULL DEFAULT '',
    kind         text    NOT NULL,
    content      text    NOT NULL,
    tokens       integer NOT NULL,
    embedding    vector(384) NOT NULL,
    UNIQUE (doc_id, strategy, idx)
);

CREATE TABLE IF NOT EXISTS chunk_terms (
    chunk_id bigint  NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    term     text    NOT NULL,
    tf       integer NOT NULL,
    PRIMARY KEY (chunk_id, term)
);

CREATE INDEX IF NOT EXISTS chunk_terms_term ON chunk_terms (term);
CREATE INDEX IF NOT EXISTS chunks_strategy ON chunks (strategy);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);
