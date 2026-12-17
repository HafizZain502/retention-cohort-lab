-- SQLite (tested on 3.53 via Python's sqlite3). Raw tables are loaded from data/sample/*.csv as text.
-- Timestamps are ISO-8601 UTC strings ending in 'Z'; unixepoch() parses them as UTC.
DROP TABLE IF EXISTS raw_users;
CREATE TABLE raw_users (
    user_id        TEXT PRIMARY KEY,
    signup_at_utc  TEXT NOT NULL,
    channel        TEXT NOT NULL,
    app_version    TEXT NOT NULL,
    is_internal    INTEGER NOT NULL
);

DROP TABLE IF EXISTS raw_events;
CREATE TABLE raw_events (
    event_id         TEXT NOT NULL,      -- not unique: retried deliveries repeat it
    user_id          TEXT NOT NULL,
    event_name       TEXT NOT NULL,
    event_at_utc     TEXT NOT NULL,
    received_at_utc  TEXT NOT NULL
);

-- One row of run parameters. Days are whole days of 86,400 seconds (UTC has no DST).
DROP TABLE IF EXISTS params;
CREATE TABLE params (
    cutoff_utc         TEXT NOT NULL,     -- snapshot instant; data at or after it does not exist
    activation_days    INTEGER NOT NULL,  -- first meaningful action must fall in [signup, signup + 7d)
    window_start_days  INTEGER NOT NULL,  -- repeat window [first_action + 7d, first_action + 35d)
    window_end_days    INTEGER NOT NULL
);

-- Cohort pairs to compare: the baseline supplies the channel weights.
DROP TABLE IF EXISTS comparison_pairs;
CREATE TABLE comparison_pairs (
    pair_id            TEXT PRIMARY KEY,
    baseline_cohort    TEXT NOT NULL,
    comparison_cohort  TEXT NOT NULL
);
