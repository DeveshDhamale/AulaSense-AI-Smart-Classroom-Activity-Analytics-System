-- CLASSMATE AI SQLite Schema (Version 1)
-- Stores ONLY aggregate session summaries and schema metadata.
-- No raw audio, raw video, biometric templates, or individual student identities are stored.

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uid TEXT NOT NULL UNIQUE,
    session_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    duration_seconds REAL NOT NULL CHECK (duration_seconds >= 0),
    movement_summary TEXT NOT NULL,
    sitting_observation INTEGER NOT NULL DEFAULT 0 CHECK (sitting_observation >= 0),
    standing_observation INTEGER NOT NULL DEFAULT 0 CHECK (standing_observation >= 0),
    head_movement_count INTEGER NOT NULL DEFAULT 0 CHECK (head_movement_count >= 0),
    body_movement_count INTEGER NOT NULL DEFAULT 0 CHECK (body_movement_count >= 0),
    posture_change_count INTEGER NOT NULL DEFAULT 0 CHECK (posture_change_count >= 0),
    eye_event_count INTEGER NOT NULL DEFAULT 0 CHECK (eye_event_count >= 0),
    eye_closure_duration REAL NOT NULL DEFAULT 0.0 CHECK (eye_closure_duration >= 0.0),
    low_noise_duration REAL NOT NULL DEFAULT 0.0 CHECK (low_noise_duration >= 0.0),
    moderate_noise_duration REAL NOT NULL DEFAULT 0.0 CHECK (moderate_noise_duration >= 0.0),
    high_noise_duration REAL NOT NULL DEFAULT 0.0 CHECK (high_noise_duration >= 0.0),
    calibration_status TEXT NOT NULL DEFAULT 'Not Run',
    source_mode TEXT NOT NULL DEFAULT 'Live Camera',
    is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_date ON sessions(session_date);
CREATE INDEX IF NOT EXISTS idx_sessions_created_at ON sessions(created_at);
