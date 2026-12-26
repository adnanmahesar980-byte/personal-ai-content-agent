ALTER TABLE linkedin_post_drafts
    ADD COLUMN title TEXT NOT NULL DEFAULT 'LinkedIn draft';

ALTER TABLE linkedin_post_drafts
    ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL;

ALTER TABLE linkedin_post_drafts
    ADD COLUMN project_name TEXT NOT NULL DEFAULT 'Unassigned project';

ALTER TABLE linkedin_post_drafts
    ADD COLUMN category TEXT NOT NULL DEFAULT 'progress'
        CHECK (category IN ('completion', 'feature', 'progress'));

ALTER TABLE linkedin_post_drafts
    ADD COLUMN markdown_path TEXT;

ALTER TABLE linkedin_post_drafts
    ADD COLUMN evidence_json TEXT NOT NULL DEFAULT '{}';

CREATE TABLE workspace_analyses (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    workspace_path TEXT NOT NULL UNIQUE,
    analysis_json TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0 CHECK (is_active IN (0, 1)),
    approved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    analyzed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_workspace_analyses_active
    ON workspace_analyses (is_active, analyzed_at DESC);
