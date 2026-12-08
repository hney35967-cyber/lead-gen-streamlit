import os
import sqlite3
from contextlib import closing
import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  lead_id TEXT PRIMARY KEY, name TEXT, email TEXT,
  service_need TEXT, budget_range TEXT, timeline TEXT, fit_score INTEGER,
  qualification TEXT NOT NULL DEFAULT 'unscored'
    CHECK (qualification IN ('unscored','qualified','nurture','unqualified')),
  escalated INTEGER NOT NULL DEFAULT 0, notes TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(lead_id),
  role TEXT NOT NULL, content TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS messages_lead_idx ON messages (lead_id, id);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(lead_id),
  slot_iso TEXT NOT NULL, slot_epoch INTEGER NOT NULL,
  name TEXT NOT NULL, email TEXT NOT NULL, summary TEXT, event_id TEXT NOT NULL,
  idempotency_key TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed','cancelled')),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS escalations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(lead_id),
  reason TEXT NOT NULL, summary TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS qualification_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(lead_id),
  fit_score INTEGER NOT NULL, qualification TEXT NOT NULL, payload TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def conn():
    d = os.path.dirname(config.DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db():
    with closing(conn()) as c:
        c.executescript(SCHEMA)
        c.commit()


def query(sql, args=()):
    with closing(conn()) as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def execute(sql, args=()):
    with closing(conn()) as c:
        c.execute(sql, args)
        c.commit()


def ensure_lead(lead_id, name=None):
    execute("INSERT OR IGNORE INTO leads (lead_id, name) VALUES (?, ?)", (lead_id, name))
    return get_lead(lead_id)


def get_lead(lead_id):
    rows = query("SELECT * FROM leads WHERE lead_id=?", (lead_id,))
    return rows[0] if rows else None


def active_booking(lead_id):
    import time
    rows = query(
        "SELECT * FROM bookings WHERE lead_id=? AND status='confirmed' AND slot_epoch>? ORDER BY slot_epoch LIMIT 1",
        (lead_id, int(time.time() * 1000)),
    )
    return rows[0] if rows else None
