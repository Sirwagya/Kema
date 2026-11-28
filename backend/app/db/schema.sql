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
    supersedes_doc text REFERENCES documents(doc_id) DEFERRABLE INITIALLY DEFERRED,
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

-- Unified doc read predicate over the baseline role rules (access_rules).
-- p_doc_id is accepted for call-site uniformity and future per-doc rules.
CREATE OR REPLACE FUNCTION role_can_read_doc(
    p_viewer_role text, p_doc_id text, p_visibility text
) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (
        SELECT 1 FROM access_rules
        WHERE viewer_role = p_viewer_role
          AND p_visibility = ANY(allowed_visibility)
    );
$$;

-- Core policy (TRD section 5): current = Approved, not superseded, visible or granted to
-- the role, at or before as_of (inclusive). Visibility/grants first, as-of clock second.
CREATE OR REPLACE FUNCTION current_approved_documents(
    p_viewer_role text, p_project_id text, p_as_of timestamptz
) RETURNS SETOF documents AS $$
    WITH visible_approved AS (
        SELECT d.* FROM documents d
        WHERE d.project_id = p_project_id
          AND d.status = 'Approved'
          AND role_can_read_doc(p_viewer_role, d.doc_id, d.visibility)  -- role ACL
          AND d.timestamp <= p_as_of                                     -- as-of clock, inclusive
    )
    SELECT v.* FROM visible_approved v
    WHERE NOT EXISTS (
        SELECT 1 FROM visible_approved s
        WHERE s.supersedes_doc = v.doc_id                -- not superseded as of as_of
    )
    ORDER BY v.timestamp DESC;
$$ LANGUAGE sql STABLE;

CREATE TABLE IF NOT EXISTS queries (
    query_id bigserial PRIMARY KEY,
    question text NOT NULL,
    viewer_role text NOT NULL,
    as_of timestamptz NOT NULL,
    answer text,
    cited_ids text[],
    refused boolean NOT NULL DEFAULT false,
    flagged_input boolean NOT NULL DEFAULT false,
    flagged_context boolean NOT NULL DEFAULT false,
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE queries ADD COLUMN IF NOT EXISTS flagged_context boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id bigserial PRIMARY KEY,
    ran_at timestamptz NOT NULL DEFAULT now(),
    passed_count integer NOT NULL,
    total integer NOT NULL,
    results jsonb NOT NULL
);

-- Indexes supporting access predicates and foreign-key joins.
CREATE INDEX IF NOT EXISTS idx_documents_project_vis ON documents (project_id, visibility);
CREATE INDEX IF NOT EXISTS idx_meetings_project_vis ON meetings (project_id, visibility);
CREATE INDEX IF NOT EXISTS idx_tasks_source_doc ON tasks (source_doc);
CREATE INDEX IF NOT EXISTS idx_chunks_vis_ts ON chunks (visibility, ts);

CREATE OR REPLACE FUNCTION find_restricted_leaks_sql(
    p_viewer_role text, p_ids text[], p_lowered text
) RETURNS text[]
LANGUAGE plpgsql STABLE AS $$
DECLARE
    v_allowed text[];
    v_leaks text[] := ARRAY[]::text[];
    v_id_leaks text[];
    r record;
BEGIN
    SELECT coalesce(allowed_visibility, ARRAY[]::text[]) INTO v_allowed
    FROM access_rules WHERE viewer_role = p_viewer_role;

    IF 'Restricted' = ANY(v_allowed) THEN
        RETURN v_leaks;
    END IF;

    IF coalesce(array_length(p_ids, 1), 0) > 0 THEN
        SELECT coalesce(array_agg(id), ARRAY[]::text[]) INTO v_id_leaks FROM (
            SELECT doc_id AS id FROM documents WHERE doc_id = ANY(p_ids) AND visibility = 'Restricted' AND NOT role_can_read_doc(p_viewer_role, doc_id, visibility)
            UNION
            SELECT meeting_id FROM meetings WHERE meeting_id = ANY(p_ids) AND visibility = 'Restricted'
            UNION
            SELECT task_id FROM tasks WHERE task_id = ANY(p_ids) AND visibility = 'Restricted'
            UNION
            SELECT message_id FROM messages WHERE message_id = ANY(p_ids) AND visibility = 'Restricted'
        ) sub;
        v_leaks := v_leaks || coalesce(v_id_leaks, ARRAY[]::text[]);
    END IF;

    FOR r IN
        SELECT p.project_id, p.project FROM projects p
        WHERE EXISTS (SELECT 1 FROM documents d WHERE d.project_id = p.project_id AND d.visibility = 'Restricted')
          AND NOT EXISTS (SELECT 1 FROM documents d WHERE d.project_id = p.project_id AND role_can_read_doc(p_viewer_role, d.doc_id, d.visibility))
    LOOP
        IF p_lowered ~ ('\m' || lower(r.project_id) || '\M') THEN
            v_leaks := array_append(v_leaks, r.project_id);
        END IF;
        IF r.project IS NOT NULL AND position(lower(r.project) in p_lowered) > 0 THEN
            v_leaks := array_append(v_leaks, r.project);
        END IF;
    END LOOP;
    RETURN v_leaks;
END $$;

-- Role-isolated persistent chat threads and multi-turn messages.
CREATE TABLE IF NOT EXISTS chat_threads (
    thread_id text PRIMARY KEY,
    viewer_role text NOT NULL CHECK (viewer_role IN ('External','Staff','Manager')),
    title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    msg_id bigserial PRIMARY KEY,
    thread_id text NOT NULL REFERENCES chat_threads(thread_id) ON DELETE CASCADE,
    viewer_role text NOT NULL CHECK (viewer_role IN ('External','Staff','Manager')),
    sender text NOT NULL CHECK (sender IN ('user','assistant')),
    content text NOT NULL,
    as_of timestamptz,
    refused boolean NOT NULL DEFAULT false,
    citations jsonb NOT NULL DEFAULT '[]'::jsonb,
    superseded_note text,
    guardrail_flag boolean NOT NULL DEFAULT false,
    context_injection_flag boolean NOT NULL DEFAULT false,
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chat_threads_role_updated ON chat_threads (viewer_role, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_chat_messages_thread_id ON chat_messages (thread_id, msg_id ASC);

-- Login: one seeded account per role for the demo, sessions in Postgres.
CREATE TABLE IF NOT EXISTS app_users (
    username text PRIMARY KEY,
    password_hash text NOT NULL,
    display_name text NOT NULL,
    role text NOT NULL CHECK (role IN ('External','Staff','Manager'))
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token text PRIMARY KEY,
    username text NOT NULL REFERENCES app_users(username) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions (expires_at);

INSERT INTO app_users (username, password_hash, display_name, role) VALUES
    ('manager',  'pbkdf2$100000$a1b2c3d4e5f60718$a5c260dcfad58d28a3786f9d838254b8985386372163537338cb6cf3a3824145', 'Ananya Iyer', 'Manager'),
    ('staff',    'pbkdf2$100000$b2c3d4e5f6071829$38a03890e5d1326f4bdf4e8b413e4a6caffca680c171c74716e1c6fc735051e4', 'Rahul Verma', 'Staff'),
    ('external', 'pbkdf2$100000$c3d4e5f60718293a$c5d231a5613d3a3b905aaf6cfb9491a72c5d3e6ac3198ab868fcb6e3fcfcdaab', 'Priya Nair', 'External')
ON CONFLICT (username) DO NOTHING;

-- Manager edits to documents: who changed what (before/after). Body edits keep
-- only lengths, so the log stays small and never copies Restricted text.
CREATE TABLE IF NOT EXISTS document_audit (
    audit_id bigserial PRIMARY KEY,
    doc_id text NOT NULL,
    actor text NOT NULL,
    actor_role text NOT NULL,
    changes jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_document_audit_doc ON document_audit (doc_id, audit_id DESC);
