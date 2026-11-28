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

-- Per-document role grants controlled by Manager/Admin.
CREATE TABLE IF NOT EXISTS doc_access_grants (
    doc_id text NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    viewer_role text NOT NULL CHECK (viewer_role IN ('External','Staff','Manager')),
    granted_by text NOT NULL DEFAULT 'Manager',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (doc_id, viewer_role)
);

-- In-chat permission requests from lower-privilege roles to document owners / Managers.
CREATE TABLE IF NOT EXISTS access_requests (
    request_id text PRIMARY KEY,
    requester_role text NOT NULL CHECK (requester_role IN ('External','Staff','Manager')),
    question text NOT NULL,
    reason text,
    thread_id text,
    target_doc_id text REFERENCES documents(doc_id) ON DELETE SET NULL,
    target_project_id text REFERENCES projects(project_id) ON DELETE SET NULL,
    approver_person_id text REFERENCES people(person_id) ON DELETE SET NULL,
    status text NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending','Approved','Denied','Revoked')),
    decision_note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_access_requests_status_created ON access_requests (status, created_at DESC);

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

-- Unified doc read predicate honoring both baseline role rules and per-doc grants.
-- SECURITY DEFINER reading only access_rules + doc_access_grants (never documents) avoids RLS recursion.
CREATE OR REPLACE FUNCTION role_can_read_doc(
    p_viewer_role text, p_doc_id text, p_visibility text
) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (
        SELECT 1 FROM access_rules
        WHERE viewer_role = p_viewer_role
          AND p_visibility = ANY(allowed_visibility)
    ) OR EXISTS (
        SELECT 1 FROM doc_access_grants
        WHERE doc_id = p_doc_id
          AND viewer_role = p_viewer_role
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
          AND role_can_read_doc(p_viewer_role, d.doc_id, d.visibility)  -- ACL + per-doc grants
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

-- Indexes supporting RLS predicates and foreign-key joins.
CREATE INDEX IF NOT EXISTS idx_documents_project_vis ON documents (project_id, visibility);
CREATE INDEX IF NOT EXISTS idx_meetings_project_vis ON meetings (project_id, visibility);
CREATE INDEX IF NOT EXISTS idx_tasks_source_doc ON tasks (source_doc);
CREATE INDEX IF NOT EXISTS idx_chunks_vis_ts ON chunks (visibility, ts);

-- Least-privilege non-superuser runtime role subject to FORCE ROW LEVEL SECURITY.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kema_app') THEN
        CREATE ROLE kema_app NOLOGIN NOSUPERUSER NOBYPASSRLS;
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO kema_app;
GRANT SELECT ON people, projects, documents, messages, tasks, meetings, practice_queries, access_rules, chunks, queries, eval_runs TO kema_app;
GRANT INSERT ON documents, chunks, queries, eval_runs TO kema_app;
GRANT UPDATE ON documents, chunks TO kema_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON doc_access_grants, access_requests TO kema_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO kema_app;

CREATE OR REPLACE FUNCTION app_viewer_role() RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT coalesce(nullif(current_setting('app.viewer_role', true), ''), 'External');
$$;

CREATE OR REPLACE FUNCTION app_allowed_visibility() RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT coalesce(
        (SELECT allowed_visibility FROM access_rules WHERE viewer_role = app_viewer_role()),
        ARRAY[]::text[]
    );
$$;

CREATE OR REPLACE FUNCTION find_restricted_leaks_sql(
    p_viewer_role text, p_ids text[], p_lowered text
) RETURNS text[]
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public AS $$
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

CREATE OR REPLACE FUNCTION resolve_access_request_target(p_search_text text)
RETURNS TABLE(doc_id text, project_id text, approver_person_id text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_doc_match text[];
    v_pid_match text[];
    v_low text := lower(coalesce(p_search_text, ''));
    v_pid text;
    v_p record;
    v_first text;
    v_cand_pid text;
    v_cand_count int := 0;
BEGIN
    v_doc_match := regexp_match(coalesce(p_search_text, ''), '\m(D\d{3}|FIXTURE\d+)\M', 'i');
    IF v_doc_match IS NOT NULL THEN
        RETURN QUERY
        SELECT d.doc_id, d.project_id, d.author_id
        FROM documents d
        WHERE upper(d.doc_id) = upper(v_doc_match[1])
        LIMIT 1;
        IF FOUND THEN
            RETURN;
        END IF;
    END IF;

    v_pid_match := regexp_match(coalesce(p_search_text, ''), '\m(P\d{3})\M', 'i');
    IF v_pid_match IS NOT NULL THEN
        v_pid := upper(v_pid_match[1]);
    ELSE
        FOR v_p IN SELECT p.project_id, p.project FROM projects p LOOP
            IF v_p.project IS NOT NULL AND position(lower(v_p.project) IN v_low) > 0 THEN
                v_pid := v_p.project_id;
                EXIT;
            END IF;
        END LOOP;
        IF v_pid IS NULL THEN
            FOR v_p IN SELECT p.project_id, p.project FROM projects p LOOP
                IF v_p.project IS NOT NULL THEN
                    v_first := lower(split_part(v_p.project, ' ', 1));
                    IF v_first ~ '^[a-z0-9]{4,}$' AND v_low ~ ('\m' || v_first || '\M') THEN
                        v_cand_pid := v_p.project_id;
                        v_cand_count := v_cand_count + 1;
                    END IF;
                END IF;
            END LOOP;
            IF v_cand_count = 1 THEN
                v_pid := v_cand_pid;
            END IF;
        END IF;
    END IF;

    IF v_pid IS NOT NULL THEN
        RETURN QUERY
        SELECT d.doc_id, d.project_id, d.author_id
        FROM documents d
        WHERE d.project_id = v_pid
        ORDER BY (d.status = 'Approved') DESC, d.timestamp DESC
        LIMIT 1;
        IF FOUND THEN
            RETURN;
        END IF;
        RETURN QUERY SELECT NULL::text, v_pid, NULL::text;
        RETURN;
    END IF;

    RETURN;
END $$;

GRANT EXECUTE ON FUNCTION role_can_read_doc(text, text, text) TO kema_app;
GRANT EXECUTE ON FUNCTION current_approved_documents(text, text, timestamptz) TO kema_app;
GRANT EXECUTE ON FUNCTION app_viewer_role() TO kema_app;
GRANT EXECUTE ON FUNCTION app_allowed_visibility() TO kema_app;
GRANT EXECUTE ON FUNCTION find_restricted_leaks_sql(text, text[], text) TO kema_app;
GRANT EXECUTE ON FUNCTION resolve_access_request_target(text) TO kema_app;

-- Row-Level Security policies enforced on all role-scoped tables.
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS documents_select_policy ON documents;
CREATE POLICY documents_select_policy ON documents
    FOR SELECT TO kema_app USING (role_can_read_doc((SELECT app_viewer_role()), doc_id, visibility));
DROP POLICY IF EXISTS documents_insert_policy ON documents;
CREATE POLICY documents_insert_policy ON documents
    FOR INSERT TO kema_app WITH CHECK ((SELECT app_viewer_role()) = 'Manager');
DROP POLICY IF EXISTS documents_update_policy ON documents;
CREATE POLICY documents_update_policy ON documents
    FOR UPDATE TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager')
    WITH CHECK ((SELECT app_viewer_role()) = 'Manager');

ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chunks_select_policy ON chunks;
CREATE POLICY chunks_select_policy ON chunks
    FOR SELECT TO kema_app USING (
        visibility = ANY(app_allowed_visibility())
        OR (source_table = 'documents' AND role_can_read_doc((SELECT app_viewer_role()), source_id, visibility))
    );
DROP POLICY IF EXISTS chunks_insert_policy ON chunks;
CREATE POLICY chunks_insert_policy ON chunks
    FOR INSERT TO kema_app WITH CHECK ((SELECT app_viewer_role()) = 'Manager');
DROP POLICY IF EXISTS chunks_update_policy ON chunks;
CREATE POLICY chunks_update_policy ON chunks
    FOR UPDATE TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager')
    WITH CHECK ((SELECT app_viewer_role()) = 'Manager');

ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS messages_select_policy ON messages;
CREATE POLICY messages_select_policy ON messages
    FOR SELECT TO kema_app USING (visibility = ANY(app_allowed_visibility()));

ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tasks_select_policy ON tasks;
CREATE POLICY tasks_select_policy ON tasks
    FOR SELECT TO kema_app USING (visibility = ANY(app_allowed_visibility()));

ALTER TABLE meetings ENABLE ROW LEVEL SECURITY;
ALTER TABLE meetings FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS meetings_select_policy ON meetings;
CREATE POLICY meetings_select_policy ON meetings
    FOR SELECT TO kema_app USING (visibility = ANY(app_allowed_visibility()));

ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS projects_select_policy ON projects;
CREATE POLICY projects_select_policy ON projects
    FOR SELECT TO kema_app USING (
        (SELECT app_viewer_role()) = 'Manager'
        OR EXISTS (
            SELECT 1 FROM documents d
            WHERE d.project_id = projects.project_id
              AND role_can_read_doc((SELECT app_viewer_role()), d.doc_id, d.visibility)
        )
    );

ALTER TABLE people ENABLE ROW LEVEL SECURITY;
ALTER TABLE people FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS people_select_policy ON people;
CREATE POLICY people_select_policy ON people
    FOR SELECT TO kema_app USING ((SELECT app_viewer_role()) IN ('Staff', 'Manager'));

ALTER TABLE practice_queries ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_queries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS practice_queries_select_policy ON practice_queries;
CREATE POLICY practice_queries_select_policy ON practice_queries
    FOR SELECT TO kema_app USING (
        (SELECT app_viewer_role()) = 'Manager'
        OR viewer_role = (SELECT app_viewer_role())
    );

ALTER TABLE queries ENABLE ROW LEVEL SECURITY;
ALTER TABLE queries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS queries_insert_policy ON queries;
CREATE POLICY queries_insert_policy ON queries
    FOR INSERT TO kema_app WITH CHECK (viewer_role = (SELECT app_viewer_role()));
DROP POLICY IF EXISTS queries_select_policy ON queries;
CREATE POLICY queries_select_policy ON queries
    FOR SELECT TO kema_app USING ((SELECT app_viewer_role()) = 'Manager');

ALTER TABLE eval_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_runs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS eval_runs_manager_policy ON eval_runs;
CREATE POLICY eval_runs_manager_policy ON eval_runs
    FOR ALL TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager')
    WITH CHECK ((SELECT app_viewer_role()) = 'Manager');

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

GRANT SELECT, INSERT, UPDATE, DELETE ON chat_threads, chat_messages TO kema_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO kema_app;

ALTER TABLE chat_threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_threads FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_threads_role_policy ON chat_threads;
CREATE POLICY chat_threads_role_policy ON chat_threads
    FOR ALL TO kema_app
    USING (viewer_role = (SELECT app_viewer_role()))
    WITH CHECK (viewer_role = (SELECT app_viewer_role()));

ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_messages_role_policy ON chat_messages;
CREATE POLICY chat_messages_role_policy ON chat_messages
    FOR ALL TO kema_app
    USING (viewer_role = (SELECT app_viewer_role()))
    WITH CHECK (viewer_role = (SELECT app_viewer_role()));

ALTER TABLE doc_access_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE doc_access_grants FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS doc_access_grants_select_policy ON doc_access_grants;
CREATE POLICY doc_access_grants_select_policy ON doc_access_grants
    FOR SELECT TO kema_app
    USING (viewer_role = (SELECT app_viewer_role()) OR (SELECT app_viewer_role()) = 'Manager');
DROP POLICY IF EXISTS doc_access_grants_manage_policy ON doc_access_grants;
CREATE POLICY doc_access_grants_manage_policy ON doc_access_grants
    FOR ALL TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager')
    WITH CHECK ((SELECT app_viewer_role()) = 'Manager');

ALTER TABLE access_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE access_requests FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS access_requests_select_policy ON access_requests;
CREATE POLICY access_requests_select_policy ON access_requests
    FOR SELECT TO kema_app
    USING (requester_role = (SELECT app_viewer_role()) OR (SELECT app_viewer_role()) = 'Manager');
DROP POLICY IF EXISTS access_requests_insert_policy ON access_requests;
CREATE POLICY access_requests_insert_policy ON access_requests
    FOR INSERT TO kema_app
    WITH CHECK (requester_role = (SELECT app_viewer_role()));
DROP POLICY IF EXISTS access_requests_manage_policy ON access_requests;
CREATE POLICY access_requests_manage_policy ON access_requests
    FOR UPDATE TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager')
    WITH CHECK ((SELECT app_viewer_role()) = 'Manager');
DROP POLICY IF EXISTS access_requests_delete_policy ON access_requests;
CREATE POLICY access_requests_delete_policy ON access_requests
    FOR DELETE TO kema_app
    USING ((SELECT app_viewer_role()) = 'Manager');
