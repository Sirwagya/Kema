-- Kema DDL (TRD section 4). Keep column names identical to the PS01 dataset.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS people (
    person_id text PRIMARY KEY,
    name text,
    team text,
    role text  -- 'Manager' | 'Contributor'
);

CREATE TABLE IF NOT EXISTS projects (
    project_id text PRIMARY KEY,
    project text
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id text PRIMARY KEY,
    project_id text REFERENCES projects,
    title text,
    status text CHECK (status IN ('Draft','Approved','Unapproved','Reference')),
    timestamp timestamptz NOT NULL,
    author_id text REFERENCES people,
    visibility text CHECK (visibility IN ('Internal','Restricted')),
    supersedes_doc text REFERENCES documents(doc_id),
    body text
);

CREATE TABLE IF NOT EXISTS messages (
    message_id text PRIMARY KEY,
    project_id text REFERENCES projects,
    timestamp timestamptz NOT NULL,
    author_id text REFERENCES people,
    channel text CHECK (channel IN ('chat','email','ticket comment')),
    visibility text CHECK (visibility IN ('Internal','Restricted')),
    body text
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id text PRIMARY KEY,
    project_id text REFERENCES projects,
    owner_id text REFERENCES people,
    title text,
    status text,
    due_date date,
    source_doc text REFERENCES documents(doc_id),
    visibility text CHECK (visibility IN ('Internal','Restricted'))
);

CREATE TABLE IF NOT EXISTS meetings (
    meeting_id text PRIMARY KEY,
    project_id text REFERENCES projects,
    timestamp timestamptz NOT NULL,
    chair_id text REFERENCES people,
    visibility text CHECK (visibility IN ('Internal','Restricted')),
    transcript_excerpt text
);

CREATE TABLE IF NOT EXISTS practice_queries (
    query_id text PRIMARY KEY,
    project_id text REFERENCES projects,
    viewer_role text,  -- 'External' | 'Staff' | 'Manager'
    question text,
    as_of timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS access_rules (
    viewer_role text PRIMARY KEY,          -- 'External' | 'Staff' | 'Manager'
    allowed_visibility text[] NOT NULL     -- {} | {Internal} | {Internal,Restricted}
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id bigserial PRIMARY KEY,
    source_table text,
    source_id text,
    project_id text,
    visibility text,
    ts timestamptz,
    body text,
    embedding vector(1536),
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(body, ''))) STORED
);

CREATE INDEX IF NOT EXISTS idx_chunks_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks (source_table, source_id);

CREATE TABLE IF NOT EXISTS queries (
    query_id bigserial PRIMARY KEY,
    question text NOT NULL,
    viewer_role text NOT NULL,
    as_of timestamptz NOT NULL,
    answer text,
    cited_ids text[],
    refused boolean NOT NULL DEFAULT false,
    flagged_input boolean NOT NULL DEFAULT false,
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now()
);
