CREATE TABLE linkedin_post_drafts (
    id INTEGER PRIMARY KEY,
    reporting_date TEXT NOT NULL,
    content TEXT NOT NULL CHECK (length(trim(content)) > 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'saved_for_later', 'posted')),
    posted_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_linkedin_post_drafts_date
    ON linkedin_post_drafts (reporting_date DESC, id DESC);
