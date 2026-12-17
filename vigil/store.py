"""SQLite storage with one short connection per request."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .model import COUNTRIES, DEVICES, FEATURES, PROFILES, features, score, train

SCHEMA = """
CREATE TABLE IF NOT EXISTS model (id INTEGER PRIMARY KEY CHECK (id=1), report TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, user TEXT NOT NULL, at TEXT NOT NULL, country TEXT NOT NULL,
    device TEXT NOT NULL, failures INTEGER NOT NULL CHECK(failures BETWEEN 0 AND 100),
    score REAL NOT NULL CHECK(score BETWEEN 0 AND 100),
    source TEXT NOT NULL CHECK(source IN ('test','simulation')),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','confirmed','dismissed')),
    version INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reviews (
    event_id INTEGER NOT NULL REFERENCES events(id), version INTEGER NOT NULL,
    status TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(event_id,version)
);
"""


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@contextmanager
def connection(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db
    finally:
        db.close()


def insert(db, event, weights, source):
    record = {**event, "score": score(weights, event), "source": source}
    return db.execute("""INSERT INTO events(user, at, country, device, failures, score, source)
        VALUES (:user,:at,:country,:device,:failures,:score,:source)""", record).lastrowid


def initialize(path):
    with connection(path) as db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        stored = db.execute("SELECT report FROM model WHERE id=1").fetchone()
        if stored:
            return json.loads(stored["report"])
        report, test = train()
        db.execute("INSERT INTO model VALUES (1,?)", (json.dumps(report),))
        for event, _ in test:
            insert(db, event, report["weights"], "test")
        return report


def validate(data):
    fields = {"user", "country", "device", "hour", "failures"}
    if not isinstance(data, dict) or set(data) != fields:
        raise Problem(400, "Send exactly user, country, device, hour and failures.")
    for key, options in (("user", PROFILES), ("country", COUNTRIES), ("device", DEVICES)):
        if type(data[key]) is not str or data[key] not in options:
            raise Problem(400, f"Unknown {key}. Choose a value from /api/options.")
    for key, limit in (("hour", 23), ("failures", 100)):
        if type(data[key]) is not int or not 0 <= data[key] <= limit:
            raise Problem(400, f"{key} must be an integer from 0 to {limit}.")
    # Keep simulations inside the final demo day, independent of the user's clock.
    return dict(user=data["user"], country=data["country"], device=data["device"],
                at=f"2026-12-16T{data['hour']:02}:00:00+00:00", failures=data["failures"])


def simulate(path, data, report):
    event = validate(data)
    with connection(path) as db:
        ident = insert(db, event, report["weights"], "simulation")
    return details(path, ident, report)


def review(path, ident, data, report):
    if (not isinstance(data, dict) or set(data) != {"status", "version"}
            or data["status"] not in ("open", "confirmed", "dismissed")
            or type(data["version"]) is not int or not 0 <= data["version"] < 2147483647):
        raise Problem(400, "Send a valid status and the current integer version.")
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status,version FROM events WHERE id=?", (ident,)).fetchone()
        if not row:
            raise Problem(404, "Event not found.")
        if row["version"] != data["version"]:
            raise Problem(409, "This record changed. Refresh and retry.")
        state = data["status"]
        if (row["status"] == "open") == (state == "open"):
            raise Problem(409, "Close an open review or reopen a closed one first.")
        db.execute("UPDATE events SET status=?, version=version+1 WHERE id=?", (state, ident))
        db.execute("INSERT INTO reviews VALUES (?,?,?,?)",
                   (ident, row["version"] + 1, state, datetime.now(timezone.utc).isoformat()))
    return details(path, ident, report)


def describe(row, report):
    item = dict(row)
    item["flagged"] = item["score"] >= report["threshold"]
    return item


def details(path, ident, report):
    with connection(path) as db:
        row = db.execute("SELECT * FROM events WHERE id=?", (ident,)).fetchone()
        if not row:
            raise Problem(404, "Event not found.")
        item = describe(row, report)
        item["signals"] = dict(zip(FEATURES, features(item)))
        item["history"] = [dict(r) for r in db.execute(
            "SELECT version,status,at FROM reviews WHERE event_id=? ORDER BY version", (ident,))]
        return item


def events(path, report):
    with connection(path) as db:
        return [describe(row, report) for row in db.execute(
            "SELECT * FROM events ORDER BY source ASC, id DESC")]


def options():
    return dict(users=list(PROFILES.values()), countries=COUNTRIES, devices=DEVICES)
