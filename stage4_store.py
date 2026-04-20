"""
Stage 4: Event storage — SQLite

Stand-in for TimescaleDB in production. Same query surface, single file.
Open events.db with any SQLite viewer to see the raw data.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    duration_sec REAL,
    summary TEXT,
    processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS kpis (
    video_id INTEGER,
    metric TEXT NOT NULL,
    value REAL,
    text_value TEXT,
    FOREIGN KEY(video_id) REFERENCES videos(id)
);

CREATE TABLE IF NOT EXISTS people (
    video_id INTEGER,
    person_idx INTEGER,
    description TEXT,
    role TEXT,
    first_seen_sec REAL,
    last_seen_sec REAL,
    FOREIGN KEY(video_id) REFERENCES videos(id)
);

CREATE TABLE IF NOT EXISTS activities (
    video_id INTEGER,
    person_idx INTEGER,
    label TEXT,
    start_sec REAL,
    end_sec REAL,
    detail TEXT,
    FOREIGN KEY(video_id) REFERENCES videos(id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER,
    source TEXT,
    event_type TEXT,
    severity TEXT,
    start_sec REAL,
    end_sec REAL,
    track_id INTEGER,
    description TEXT,
    FOREIGN KEY(video_id) REFERENCES videos(id)
);

CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_severity ON events(severity);
CREATE INDEX IF NOT EXISTS idx_activities_label ON activities(label);
"""


def store(fused: dict, video_path: str, db_path: Path) -> int:
    """Write fused analysis to SQLite. Returns video_id."""
    print(f"\n[Stage 4] Writing to {db_path}...")

    # Fresh DB each run for simplicity (prototype).
    # Production would APPEND, partition by store_id + date.
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)

    cur = conn.execute(
        "INSERT INTO videos (path, duration_sec, summary) VALUES (?, ?, ?)",
        (video_path, fused["kpis"]["video_duration_sec"], fused["video_summary"]),
    )
    video_id = cur.lastrowid

    for k, v in fused["kpis"].items():
        if isinstance(v, (int, float)):
            conn.execute(
                "INSERT INTO kpis (video_id, metric, value) VALUES (?, ?, ?)",
                (video_id, k, float(v)),
            )
        else:
            conn.execute(
                "INSERT INTO kpis (video_id, metric, text_value) VALUES (?, ?, ?)",
                (video_id, k, str(v) if v is not None else None),
            )

    for idx, p in enumerate(fused["people"]):
        conn.execute(
            "INSERT INTO people (video_id, person_idx, description, role, first_seen_sec, last_seen_sec) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (video_id, idx, p["person_description"], p["role"],
             p["first_seen_sec"], p["last_seen_sec"]),
        )
        for a in p.get("activities", []):
            conn.execute(
                "INSERT INTO activities (video_id, person_idx, label, start_sec, end_sec, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (video_id, idx, a["label"], a["start_sec"], a["end_sec"], a.get("detail", "")),
            )

    for e in fused["events"]:
        conn.execute(
            "INSERT INTO events (video_id, source, event_type, severity, start_sec, end_sec, track_id, description) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (video_id, e["source"], e["event_type"], e["severity"],
             e["start_sec"], e["end_sec"], e.get("track_id"), e["description"]),
        )

    conn.commit()
    conn.close()

    print(f"[Stage 4] Stored {len(fused['events'])} events, {len(fused['people'])} people.")
    return video_id
