-- Optional semantic RAG store (pgvector image already used in docker-compose)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS knowledge_embeddings (
    id TEXT PRIMARY KEY,
    source TEXT,
    content TEXT NOT NULL,
    node_id TEXT,
    embedding vector(256),
    backend TEXT DEFAULT 'hash',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS knowledge_embeddings_embedding_idx
    ON knowledge_embeddings USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 50);
