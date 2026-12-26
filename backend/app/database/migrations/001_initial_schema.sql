CREATE TABLE projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'paused', 'archived')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE tasks (
    id INTEGER PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    priority TEXT NOT NULL DEFAULT 'normal'
        CHECK (priority IN ('low', 'normal', 'high')),
    due_date TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE activity_sources (
    id INTEGER PRIMARY KEY,
    source_type TEXT NOT NULL
        CHECK (source_type IN ('git', 'development', 'task', 'documentation', 'learning')),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    path TEXT,
    configuration TEXT NOT NULL DEFAULT '{}',
    is_approved INTEGER NOT NULL DEFAULT 0 CHECK (is_approved IN (0, 1)),
    is_enabled INTEGER NOT NULL DEFAULT 0 CHECK (is_enabled IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (source_type, name)
);

CREATE TABLE activity_logs (
    id INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES activity_sources(id) ON DELETE SET NULL,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    source_record_id TEXT,
    activity_type TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    occurred_at TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'observed'
        CHECK (verification_status IN (
            'observed', 'user_confirmed', 'evidence_supported', 'unverified'
        )),
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (source_id, source_record_id)
);

CREATE TABLE achievements (
    id INTEGER PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    reporting_date TEXT NOT NULL,
    description TEXT NOT NULL CHECK (length(trim(description)) > 0),
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN (
            'observed', 'user_confirmed', 'evidence_supported', 'unverified'
        )),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE achievement_evidence (
    achievement_id INTEGER NOT NULL REFERENCES achievements(id) ON DELETE CASCADE,
    activity_log_id INTEGER NOT NULL REFERENCES activity_logs(id) ON DELETE CASCADE,
    PRIMARY KEY (achievement_id, activity_log_id)
);

CREATE TABLE daily_plans (
    id INTEGER PRIMARY KEY,
    plan_date TEXT NOT NULL UNIQUE,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'confirmed')),
    confirmed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE daily_plan_tasks (
    daily_plan_id INTEGER NOT NULL REFERENCES daily_plans(id) ON DELETE CASCADE,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0 CHECK (position >= 0),
    PRIMARY KEY (daily_plan_id, task_id)
);

CREATE TABLE daily_reports (
    id INTEGER PRIMARY KEY,
    reporting_date TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'completed', 'needs_review', 'failed')),
    report_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE content_drafts (
    id INTEGER PRIMARY KEY,
    reporting_date TEXT NOT NULL,
    draft_type TEXT NOT NULL DEFAULT 'standard'
        CHECK (draft_type IN ('standard', 'regenerated')),
    content TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'edited', 'approved', 'rejected', 'saved_for_later')),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE UNIQUE INDEX ux_content_drafts_one_standard_per_date
    ON content_drafts (reporting_date)
    WHERE draft_type = 'standard';

CREATE TABLE draft_reviews (
    id INTEGER PRIMARY KEY,
    draft_id INTEGER NOT NULL REFERENCES content_drafts(id) ON DELETE RESTRICT,
    action TEXT NOT NULL
        CHECK (action IN ('edited', 'approved', 'rejected', 'saved_for_later')),
    notes TEXT NOT NULL DEFAULT '',
    reviewed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    notification_type TEXT NOT NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    read_at TEXT
);

CREATE TABLE scheduler_runs (
    id INTEGER PRIMARY KEY,
    run_key TEXT NOT NULL UNIQUE,
    reporting_date TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('pending', 'running', 'completed', 'partial', 'failed')),
    started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at TEXT,
    error_category TEXT
);

CREATE TABLE settings (
    key TEXT PRIMARY KEY CHECK (length(trim(key)) > 0),
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_tasks_project_status ON tasks (project_id, status);
CREATE INDEX ix_activity_logs_occurred_at ON activity_logs (occurred_at);
CREATE INDEX ix_activity_logs_project_occurred_at
    ON activity_logs (project_id, occurred_at);
CREATE INDEX ix_activity_logs_source ON activity_logs (source_id);
CREATE INDEX ix_achievements_reporting_date ON achievements (reporting_date);
CREATE INDEX ix_daily_plan_tasks_task ON daily_plan_tasks (task_id);
CREATE INDEX ix_draft_reviews_draft_reviewed ON draft_reviews (draft_id, reviewed_at);
CREATE INDEX ix_notifications_unread ON notifications (read_at, created_at);
CREATE INDEX ix_scheduler_runs_reporting_date ON scheduler_runs (reporting_date);
