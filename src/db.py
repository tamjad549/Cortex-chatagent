"""M3 - SQLite storage: conversation logs, session status (bot / handoff / resolved), analytics."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "logs" / "chat.db"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    DB_PATH.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            role TEXT NOT NULL,
            text TEXT NOT NULL,
            found INTEGER,
            sources TEXT,
            created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
            session_id TEXT PRIMARY KEY,
            channel TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'bot',
            miss_count INTEGER NOT NULL DEFAULT 0,
            handoff_reason TEXT,
            updated_at TEXT NOT NULL);
        """)


def find_session(session_id):
    with conn() as c:
        row = c.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        return dict(row) if row else None


def get_session(session_id, channel):
    s = find_session(session_id)
    if s:
        return s
    with conn() as c:
        c.execute("INSERT INTO sessions(session_id, channel, updated_at) VALUES (?,?,?)",
                  (session_id, channel, now()))
    return find_session(session_id)


def set_status(session_id, status, reason=None):
    with conn() as c:
        c.execute("""UPDATE sessions SET status=?, miss_count=0,
                     handoff_reason=COALESCE(?, handoff_reason), updated_at=?
                     WHERE session_id=?""", (status, reason, now(), session_id))


def set_misses(session_id, n):
    with conn() as c:
        c.execute("UPDATE sessions SET miss_count=?, updated_at=? WHERE session_id=?",
                  (n, now(), session_id))


def add_message(session_id, channel, role, text, found=None, sources=None):
    with conn() as c:
        c.execute("""INSERT INTO messages(session_id, channel, role, text, found, sources, created_at)
                     VALUES (?,?,?,?,?,?,?)""",
                  (session_id, channel, role, text,
                   None if found is None else int(found),
                   ",".join(sources or []), now()))


def get_messages(session_id, after_id=0):
    with conn() as c:
        rows = c.execute("SELECT * FROM messages WHERE session_id=? AND id>? ORDER BY id",
                         (session_id, after_id)).fetchall()
        return [dict(r) for r in rows]


def list_handoffs():
    with conn() as c:
        rows = c.execute("""
            SELECT s.session_id, s.channel, s.handoff_reason, s.updated_at,
                   (SELECT text FROM messages m WHERE m.session_id=s.session_id
                    AND m.role='customer' ORDER BY m.id DESC LIMIT 1) AS last_customer_message
            FROM sessions s WHERE s.status='handoff' ORDER BY s.updated_at""").fetchall()
        return [dict(r) for r in rows]


def list_sessions(limit: int = 50, channel: str | None = None, status: str | None = None):
    clauses = []
    params = []
    if channel:
        clauses.append("s.channel=?")
        params.append(channel)
    if status:
        clauses.append("s.status=?")
        params.append(status)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with conn() as c:
        rows = c.execute(f"""
            SELECT s.session_id, s.channel, s.status, s.miss_count, s.handoff_reason, s.updated_at,
                   (SELECT COUNT(*) FROM messages m WHERE m.session_id=s.session_id) AS message_count,
                   (SELECT text FROM messages m WHERE m.session_id=s.session_id
                    AND m.role='customer' ORDER BY m.id DESC LIMIT 1) AS last_customer_message
            FROM sessions s {where} ORDER BY s.updated_at DESC LIMIT ?""", params).fetchall()
        return [dict(r) for r in rows]


def analytics():
    with conn() as c:
        one = lambda sql: c.execute(sql).fetchone()[0]
        answered = one("SELECT COUNT(*) FROM messages WHERE role='customer' AND found=1")
        unanswered = one("SELECT COUNT(*) FROM messages WHERE role='customer' AND found=0")
        rate = round(100 * answered / (answered + unanswered), 1) if (answered + unanswered) else 0.0
        return {
            "total_sessions": one("SELECT COUNT(*) FROM sessions"),
            "active_bot_sessions": one("SELECT COUNT(*) FROM sessions WHERE status='bot'"),
            "resolved_sessions": one("SELECT COUNT(*) FROM sessions WHERE status='resolved'"),
            "total_customer_messages": one("SELECT COUNT(*) FROM messages WHERE role='customer'"),
            "answered": answered,
            "unanswered": unanswered,
            "answer_rate_percent": rate,
            "handoffs_total": one("SELECT COUNT(*) FROM sessions WHERE handoff_reason IS NOT NULL"),
            "handoffs_waiting": one("SELECT COUNT(*) FROM sessions WHERE status='handoff'"),
            "by_channel": [dict(r) for r in c.execute(
                """SELECT channel,
                          COUNT(*) AS messages,
                          SUM(CASE WHEN found=1 THEN 1 ELSE 0 END) AS answered,
                          SUM(CASE WHEN found=0 THEN 1 ELSE 0 END) AS unanswered
                   FROM messages WHERE role='customer' GROUP BY channel""")],
            "by_day": [dict(r) for r in c.execute(
                """SELECT substr(created_at,1,10) AS day, COUNT(*) AS messages
                   FROM messages WHERE role='customer' GROUP BY day ORDER BY day""")],
            "top_unanswered": [dict(r) for r in c.execute(
                """SELECT text AS question, COUNT(*) AS times FROM messages
                   WHERE role='customer' AND found=0 GROUP BY text
                   ORDER BY times DESC LIMIT 5""")],
        }