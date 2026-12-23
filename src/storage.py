"""SQLite store: finished summaries (so each paper is processed once) and feedback."""
import json
import os
import sqlite3
from contextlib import closing

from src import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS summaries (
    key TEXT PRIMARY KEY,
    result TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS usage (
    day TEXT PRIMARY KEY,
    papers INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY,
    name TEXT,
    rating INTEGER NOT NULL,
    comments TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _connect():
    folder = os.path.dirname(config.DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    db = sqlite3.connect(config.DB_PATH, timeout=10)
    db.executescript(SCHEMA)
    return closing(db)


def get_summary(key):
    with _connect() as db:
        row = db.execute("SELECT result FROM summaries WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def save_summary(key, result):
    with _connect() as db, db:
        db.execute(
            "INSERT OR REPLACE INTO summaries (key, result) VALUES (?, ?)",
            (key, json.dumps(result)),
        )


def take_daily_slot(limit, kind=""):
    """Count one new paper, or something else. False when today's limit is already reached."""
    with _connect() as db, db:
        row = db.execute(
            "INSERT INTO usage (day, papers) SELECT DATE('now') || ?, 1 WHERE ? > 0 "
            "ON CONFLICT (day) DO UPDATE SET papers = papers + 1 WHERE papers < ? "
            "RETURNING papers",
            (kind, limit, limit),
        ).fetchone()
    return row is not None


def save_feedback(name, rating, comments):
    with _connect() as db, db:
        db.execute(
            "INSERT INTO feedback (name, rating, comments) VALUES (?, ?, ?)",
            (name, rating, comments),
        )
