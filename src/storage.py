"""Finished summaries (so each paper is processed once) and daily limits.

In SUMMARIQ_FEEDBACK_DB, an online Postgres database, because many hosts lose their files when
nobody uses the app. Without it, in a SQLite file, which also has the reviews then.
"""
import json
import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime

import psycopg

from src import config

logger = logging.getLogger("summariq")

KEEP_DAYS = 90  # the privacy note on the page says this too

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
ONLINE_TABLES = (
    "CREATE TABLE IF NOT EXISTS summaries (key TEXT PRIMARY KEY, result TEXT NOT NULL, "
    "created TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, papers INTEGER NOT NULL)",
)
_ready = set()  # the online databases that have the tables


class Unavailable(Exception):
    """The message is safe to show to the visitor."""


def connect():
    """The SQLite file."""
    folder = os.path.dirname(config.DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    db = sqlite3.connect(config.DB_PATH, timeout=10)
    db.executescript(SCHEMA)
    return db


def connect_online():
    return psycopg.connect(
        config.FEEDBACK_DB,
        connect_timeout=15,  # a database that sleeps needs a moment to wake up
        prepare_threshold=None,  # does not work with every connection pooler
    )


@contextmanager
def _run():
    """Gives a function that runs one statement. All of them are saved at the end, or none."""
    if not config.FEEDBACK_DB:
        with closing(connect()) as db, db:
            yield lambda sql, values: db.execute(sql.replace("%s", "?"), values)
        return
    try:
        with connect_online() as db:
            if config.FEEDBACK_DB not in _ready:
                for table in ONLINE_TABLES:
                    db.execute(table)
                db.commit()
                _ready.add(config.FEEDBACK_DB)
            yield db.execute
    except psycopg.Error as e:
        logger.exception("The online database does not work")
        raise Unavailable(
            "SummarIQ cannot reach its database right now. Please try again in a minute."
        ) from e


def get_summary(key):
    with _run() as run:
        row = run("SELECT result FROM summaries WHERE key = %s", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def save_summary(key, result):
    old = (
        f"now() - interval '{KEEP_DAYS} days'" if config.FEEDBACK_DB
        else f"datetime('now', '-{KEEP_DAYS} days')"
    )
    try:
        with _run() as run:
            run(
                "INSERT INTO summaries (key, result) VALUES (%s, %s) ON CONFLICT (key) "
                "DO UPDATE SET result = excluded.result, created = CURRENT_TIMESTAMP",
                (key, json.dumps(result)),
            )
            run(f"DELETE FROM summaries WHERE created < {old}", ())
    except Unavailable:
        pass  # it is in the log, and the visitor still gets the result


def take_daily_slot(limit, kind=""):
    """Count one new paper, or something else. False when today's limit is already reached."""
    if limit <= 0:
        return False
    with _run() as run:
        row = run(
            "INSERT INTO usage (day, papers) VALUES (%s, 1) ON CONFLICT (day) "
            "DO UPDATE SET papers = usage.papers + 1 WHERE usage.papers < %s RETURNING papers",
            (datetime.now(UTC).date().isoformat() + kind, limit),
        ).fetchone()
    return row is not None
