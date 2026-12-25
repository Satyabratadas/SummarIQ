"""Reviews from visitors: in an online Postgres database, or in SQLite without one.

Hosts that lose their files would lose the reviews too, so SUMMARIQ_FEEDBACK_DB is for those.
To read them: python -m src.reviews
"""
import logging
from contextlib import closing

import psycopg

from src import config, storage

logger = logging.getLogger("summariq")

TABLE = """
CREATE TABLE IF NOT EXISTS feedback (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created TIMESTAMPTZ NOT NULL DEFAULT now(),
    rating INTEGER NOT NULL,
    comments TEXT,
    name TEXT,
    paper TEXT,
    version TEXT
)
"""
COLUMNS = ("rating", "comments", "name", "paper", "version")
INSERT = f"INSERT INTO feedback ({', '.join(COLUMNS)}) VALUES (%s, %s, %s, %s, %s)"
NEWEST = f"SELECT created, {', '.join(COLUMNS)} FROM feedback ORDER BY id DESC LIMIT %s"
TOTALS = "SELECT count(*), avg(rating) FROM feedback"


class NotSaved(Exception):
    """The message is safe to show to the visitor."""


def save(**review):
    """Save one review with the fields in COLUMNS."""
    values = tuple(review[name] for name in COLUMNS)
    if not config.FEEDBACK_DB:
        with _sqlite() as db, db:
            db.execute(INSERT.replace("%s", "?"), values)
        return
    try:
        with _postgres() as db:
            db.execute(TABLE)
            db.execute(INSERT, values)
    except psycopg.Error as e:
        logger.exception("A review was not saved")
        raise NotSaved("Your feedback could not be saved. Please try again in a minute.") from e


def newest(limit=20):
    """How many reviews there are, their average rating, and the newest ones."""
    if config.FEEDBACK_DB:
        with _postgres() as db:
            db.execute(TABLE)
            return *db.execute(TOTALS).fetchone(), db.execute(NEWEST, (limit,)).fetchall()
    with _sqlite() as db:
        newest_ones = db.execute(NEWEST.replace("%s", "?"), (limit,)).fetchall()
        return *db.execute(TOTALS).fetchone(), newest_ones


def _postgres():
    return psycopg.connect(
        config.FEEDBACK_DB,
        connect_timeout=15,  # a database that sleeps needs a moment to wake up
        prepare_threshold=None,  # does not work with every connection pooler
    )


def _sqlite():
    db = storage.connect()
    known = {row[1] for row in db.execute("PRAGMA table_info(feedback)")}
    for name in ("paper", "version"):  # databases from before these were saved
        if name not in known:
            db.execute(f"ALTER TABLE feedback ADD COLUMN {name} TEXT")
    return closing(db)


def main():
    where = "the online database" if config.FEEDBACK_DB else config.DB_PATH
    try:
        count, average, reviews = newest()
    except psycopg.Error as e:
        raise SystemExit(f"Cannot read {where}: {e}") from None
    print(f"{count} reviews in {where}" + (f", {average:.1f} of 5 on average" if count else ""))
    for created, rating, comments, name, paper, version in reviews:
        print(f"\n{str(created)[:16]}  {rating}/5  {_plain(name or 'no name')}")
        if paper:
            print(f"  about {paper} (version {version})")
        if comments:
            print("  " + _plain(comments).replace("\n", "\n  "))


def _plain(text):
    """Without control characters, which could change what the terminal shows."""
    return "".join(c for c in text if c == "\n" or c.isprintable())


if __name__ == "__main__":
    main()
