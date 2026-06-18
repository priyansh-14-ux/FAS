import sqlite3
import pandas as pd
import shutil
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager

DB_NAME = "attendance.db"


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# Keep _get_conn for legacy internal use but prefer context manager
def _get_conn():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS persons (
                roll_no   TEXT PRIMARY KEY,
                user_id   TEXT,
                name      TEXT,
                embedding BLOB,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                roll_no    TEXT,
                name       TEXT,
                day        TEXT,
                ts         TEXT,
                event      TEXT,
                confidence REAL
            )
        """)


def upsert_person(roll_no, user_id, name, embedding):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO persons (roll_no, user_id, name, embedding)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(roll_no) DO UPDATE SET
                name=excluded.name,
                embedding=excluded.embedding,
                is_active=1
        """, (roll_no, user_id, name, embedding.tobytes()))


def get_all_persons(active_only=True):
    with get_conn() as conn:
        query = "SELECT * FROM persons"
        if active_only:
            query += " WHERE is_active = 1"
        return [dict(row) for row in conn.execute(query).fetchall()]


def insert_attendance(roll_no, name, day, ts, event, confidence):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO attendance (roll_no, name, day, ts, event, confidence) VALUES (?,?,?,?,?,?)",
            (roll_no, name, day, ts, event, confidence)
        )


def fetch_attendance(day):
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM attendance WHERE day = ? ORDER BY ts", (day,)
        ).fetchall()]


def fetch_attendance_range(start, end, event=None):
    with get_conn() as conn:
        if event:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE day >= ? AND day <= ? AND event = ? ORDER BY day, ts",
                (start, end, event)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE day >= ? AND day <= ? ORDER BY day, ts",
                (start, end)
            ).fetchall()
        return [dict(r) for r in rows]


def deactivate_person(roll_no):
    with get_conn() as conn:
        conn.execute("UPDATE persons SET is_active = 0 WHERE roll_no = ?", (roll_no,))


def export_to_excel(path="attendance.xlsx"):
    with get_conn() as conn:
        df = pd.read_sql_query("SELECT * FROM attendance ORDER BY day, ts", conn)
    df.to_excel(path, index=False)
    return Path(path)


def export_today_excel(path="attendance_today.xlsx"):
    today = datetime.now().date().isoformat()
    with get_conn() as conn:
        df = pd.read_sql_query(
            "SELECT * FROM attendance WHERE day = ? ORDER BY ts", conn, params=(today,)
        )
    df.to_excel(path, index=False)
    return Path(path)


def backup_db():
    backup_path = Path(f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
    shutil.copy(DB_NAME, backup_path)
    return backup_path
