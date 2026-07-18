-- Cab Compare Churn Project — Phase 1: Schema
-- Target engine: DuckDB (works unmodified in SQLite/Postgres with minor type tweaks)

-- =========================================================
-- users: one row per user, static/slowly-changing attributes
-- =========================================================
CREATE TABLE IF NOT EXISTS users (
    user_id             VARCHAR PRIMARY KEY,
    persona             VARCHAR NOT NULL,      -- ground-truth label, hidden from analysis notebooks until Phase 7
    install_date        DATE NOT NULL,
    acquisition_channel VARCHAR NOT NULL,      -- e.g. organic, paid_social, referral, app_store_search
    city                VARCHAR NOT NULL,
    device_os           VARCHAR NOT NULL,      -- android / ios
    initial_app_version VARCHAR NOT NULL
);

-- =========================================================
-- events: the raw event log (this is the "large-scale" table)
-- =========================================================
CREATE TABLE IF NOT EXISTS events (
    event_id        VARCHAR PRIMARY KEY,
    user_id         VARCHAR NOT NULL REFERENCES users(user_id),
    session_id      VARCHAR NOT NULL,
    event_timestamp TIMESTAMP NOT NULL,
    event_name      VARCHAR NOT NULL,          -- see event_taxonomy.py for allowed values
    screen          VARCHAR,                   -- nullable: ~3% dirty rows will null this out deliberately
    app_version     VARCHAR NOT NULL,
    properties      JSON                       -- event-specific payload, e.g. {"fare_amount": 245.0, "provider": "X"}
);

-- =========================================================
-- outcomes: one row per user, the label table for churn/survival analysis
-- =========================================================
CREATE TABLE IF NOT EXISTS outcomes (
    user_id         VARCHAR PRIMARY KEY REFERENCES users(user_id),
    uninstall_date  DATE,                      -- NULL if still active at end of observation window
    observed_until  DATE NOT NULL,             -- censoring date: uninstall_date if uninstalled, else window end
    is_churned      BOOLEAN NOT NULL           -- convenience flag, redundant with uninstall_date IS NOT NULL
);

-- =========================================================
-- ground_truth_loops: NOT touched by any analysis notebook until Phase 7 validation
-- (also written as ground_truth.json for the Python generator; this table mirrors it for SQL-side checks)
-- =========================================================
CREATE TABLE IF NOT EXISTS ground_truth_loops (
    loop_id           VARCHAR PRIMARY KEY,
    loop_name         VARCHAR NOT NULL,
    event_sequence    VARCHAR NOT NULL,        -- e.g. 'fare_mismatch_on_provider>route_entered>fares_loaded>deeplink_clicked'
    planted_hazard_ratio DOUBLE NOT NULL,
    affected_persona  VARCHAR NOT NULL
);
