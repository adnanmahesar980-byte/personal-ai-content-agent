CREATE TABLE automatic_draft_reservations (
    reservation_id TEXT PRIMARY KEY,
    local_date TEXT NOT NULL,
    slot_number INTEGER NOT NULL CHECK (slot_number IN (1, 2)),
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    commit_hash TEXT NOT NULL,
    approval_reason TEXT,
    status TEXT NOT NULL CHECK (status IN ('reserved', 'consumed')),
    post_id INTEGER REFERENCES linkedin_post_drafts(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (local_date, slot_number),
    UNIQUE (project_id, commit_hash, local_date),
    CHECK (
        slot_number = 1
        OR length(trim(coalesce(approval_reason, ''))) > 0
    )
);
