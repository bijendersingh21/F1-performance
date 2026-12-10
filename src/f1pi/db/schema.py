"""SQLite schema definition for the small starting schema (revised plan)."""

import sqlite3

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS seasons (
    season INTEGER PRIMARY KEY,
    era TEXT NOT NULL,
    is_in_progress INTEGER NOT NULL DEFAULT 0,
    win_points REAL NOT NULL DEFAULT 25.0
);

CREATE TABLE IF NOT EXISTS circuits (
    circuit_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    locality TEXT,
    country TEXT,
    lat REAL,
    long REAL
);

CREATE TABLE IF NOT EXISTS drivers (
    driver_id TEXT PRIMARY KEY,
    code TEXT,
    permanent_number INTEGER,
    given_name TEXT NOT NULL,
    family_name TEXT NOT NULL,
    date_of_birth TEXT,
    nationality TEXT,
    url TEXT
);

CREATE TABLE IF NOT EXISTS driver_source_map (
    source TEXT NOT NULL,
    source_driver_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    PRIMARY KEY (source, source_driver_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

CREATE TABLE IF NOT EXISTS constructors (
    constructor_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    nationality TEXT,
    url TEXT
);

CREATE TABLE IF NOT EXISTS engine_supplier (
    season INTEGER NOT NULL,
    constructor_id TEXT NOT NULL,
    supplier_name TEXT NOT NULL,
    PRIMARY KEY (season, constructor_id),
    FOREIGN KEY (season) REFERENCES seasons(season),
    FOREIGN KEY (constructor_id) REFERENCES constructors(constructor_id)
);

CREATE TABLE IF NOT EXISTS races (
    race_id TEXT PRIMARY KEY,
    season INTEGER NOT NULL,
    round INTEGER NOT NULL,
    race_name TEXT NOT NULL,
    circuit_id TEXT NOT NULL,
    race_date TEXT NOT NULL,
    race_time TEXT,
    is_sprint_weekend INTEGER NOT NULL DEFAULT 0,
    weather_condition TEXT NOT NULL DEFAULT 'unknown',
    flagged_unequal_or_orders INTEGER NOT NULL DEFAULT 0,
    UNIQUE (season, round),
    FOREIGN KEY (season) REFERENCES seasons(season),
    FOREIGN KEY (circuit_id) REFERENCES circuits(circuit_id)
);

CREATE TABLE IF NOT EXISTS results (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    constructor_id TEXT NOT NULL,
    car_number INTEGER,
    grid INTEGER,
    position INTEGER,
    position_text TEXT NOT NULL,
    points REAL NOT NULL DEFAULT 0.0,
    normalised_points REAL NOT NULL DEFAULT 0.0,
    laps INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    dnf_category TEXT NOT NULL,
    cause_uncertain INTEGER NOT NULL DEFAULT 0,
    missing_reason TEXT,
    time_millis INTEGER,
    fastest_lap_rank INTEGER,
    fastest_lap_time_ms INTEGER,
    PRIMARY KEY (race_id, driver_id),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id),
    FOREIGN KEY (constructor_id) REFERENCES constructors(constructor_id)
);

CREATE TABLE IF NOT EXISTS qualifying (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    constructor_id TEXT NOT NULL,
    position INTEGER,
    q1_ms INTEGER,
    q2_ms INTEGER,
    q3_ms INTEGER,
    best_ms INTEGER,
    session_reached TEXT,
    missing_reason TEXT,
    PRIMARY KEY (race_id, driver_id),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id),
    FOREIGN KEY (constructor_id) REFERENCES constructors(constructor_id)
);

CREATE TABLE IF NOT EXISTS pit_stops (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    stop_number INTEGER NOT NULL,
    lap INTEGER NOT NULL,
    time_of_day TEXT,
    duration_ms INTEGER,
    PRIMARY KEY (race_id, driver_id, stop_number),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

CREATE TABLE IF NOT EXISTS lap_times (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    lap INTEGER NOT NULL,
    position INTEGER,
    time_ms INTEGER,
    PRIMARY KEY (race_id, driver_id, lap),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

CREATE TABLE IF NOT EXISTS overtakes (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    source TEXT NOT NULL,
    completed_overtakes INTEGER,
    opportunities_count INTEGER,
    close_attempts_count INTEGER,
    threshold_sec REAL,
    PRIMARY KEY (race_id, driver_id, source),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

-- Stored strictly for official FIA/Jolpica standings reconciliation tests;
-- excluded from all analytical views per plan rules.
CREATE TABLE IF NOT EXISTS sprint_results (
    race_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    constructor_id TEXT NOT NULL,
    position INTEGER,
    points REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL,
    PRIMARY KEY (race_id, driver_id),
    FOREIGN KEY (race_id) REFERENCES races(race_id),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id),
    FOREIGN KEY (constructor_id) REFERENCES constructors(constructor_id)
);

CREATE TABLE IF NOT EXISTS official_standings (
    season INTEGER NOT NULL,
    driver_id TEXT NOT NULL,
    position INTEGER,
    points REAL NOT NULL,
    wins INTEGER NOT NULL,
    PRIMARY KEY (season, driver_id),
    FOREIGN KEY (season) REFERENCES seasons(season),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

CREATE TABLE IF NOT EXISTS source_discrepancies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    scope TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    expected_value TEXT,
    computed_value TEXT,
    reason TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_results_constructor_race ON results(constructor_id, race_id);
CREATE INDEX IF NOT EXISTS idx_qualifying_constructor_race ON qualifying(constructor_id, race_id);
CREATE INDEX IF NOT EXISTS idx_races_season ON races(season, round);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    """Create all tables and indexes if they do not exist."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()
