PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    job_title TEXT NOT NULL,
    location TEXT,
    job_type TEXT,
    applied_date TEXT NOT NULL,
    job_link TEXT,
    application_source TEXT,
    status TEXT NOT NULL DEFAULT 'Applied'
        CHECK (status IN ('Applied', 'Under Review', 'Interview', 'Offer', 'Rejected', 'Withdrawn')),
    notes TEXT,
    FOREIGN KEY (user_id) REFERENCES users (user_id)
);

CREATE TABLE IF NOT EXISTS interviews (
    interview_id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    round_name TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    mode TEXT,
    preparation_notes TEXT,
    interview_questions TEXT,
    feedback TEXT,
    FOREIGN KEY (application_id) REFERENCES applications (application_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS status_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('Applied', 'Under Review', 'Interview', 'Offer', 'Rejected', 'Withdrawn')),
    changed_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications (application_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_applications_user_id
    ON applications (user_id);

CREATE INDEX IF NOT EXISTS idx_interviews_application_id
    ON interviews (application_id);

CREATE INDEX IF NOT EXISTS idx_status_history_application_id
    ON status_history (application_id);
