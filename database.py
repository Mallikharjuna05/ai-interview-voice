"""
database.py
------------
SQLite persistence layer for the AI Interview Assistant.

Tables:
    users(id, name, email, password_hash, created_at)
    interview_sessions(id, user_id, mode, resume_filename, detected_skills,
                        started_at, completed_at, overall_score,
                        communication_score, confidence_score, technical_score,
                        verdict, strengths, weaknesses, status)
    interview_responses(id, session_id, question_id, question_text, answer_text,
                         overall_score, communication_score, confidence_score,
                         technical_score, tips, created_at)
"""

import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "interview_assistant.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    mode TEXT NOT NULL,
    resume_filename TEXT DEFAULT '',
    detected_skills TEXT DEFAULT '',
    started_at TEXT NOT NULL,
    completed_at TEXT,
    overall_score REAL DEFAULT 0,
    communication_score REAL DEFAULT 0,
    confidence_score REAL DEFAULT 0,
    technical_score REAL DEFAULT 0,
    verdict TEXT DEFAULT '',
    strengths TEXT DEFAULT '[]',
    weaknesses TEXT DEFAULT '[]',
    status TEXT DEFAULT 'in_progress',
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS interview_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    overall_score REAL NOT NULL,
    communication_score REAL NOT NULL,
    confidence_score REAL NOT NULL,
    technical_score REAL NOT NULL,
    tips TEXT DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES interview_sessions(id)
);
"""


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def now():
    return datetime.utcnow().isoformat()


# ---------- Users ----------

def create_user(name, email, password_hash):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        (name, email, password_hash, now()),
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return user_id


def get_user_by_email(email):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


# ---------- Sessions ----------

def create_session(user_id, mode, resume_filename="", detected_skills=None):
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO interview_sessions (user_id, mode, resume_filename, detected_skills, started_at, status)
           VALUES (?, ?, ?, ?, ?, 'in_progress')""",
        (user_id, mode, resume_filename, json.dumps(detected_skills or []), now()),
    )
    conn.commit()
    session_id = cur.lastrowid
    conn.close()
    return session_id


def save_response(session_id, question_id, question_text, answer_text, feedback):
    conn = get_connection()
    conn.execute(
        """INSERT INTO interview_responses
           (session_id, question_id, question_text, answer_text, overall_score,
            communication_score, confidence_score, technical_score, tips, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            session_id, question_id, question_text, answer_text,
            feedback["overall_score"], feedback["communication_score"],
            feedback["confidence_score"], feedback["technical_score"],
            json.dumps(feedback["tips"]), now(),
        ),
    )
    conn.commit()
    conn.close()


def complete_session(session_id, report):
    conn = get_connection()
    conn.execute(
        """UPDATE interview_sessions SET completed_at=?, overall_score=?, communication_score=?,
           confidence_score=?, technical_score=?, verdict=?, strengths=?, weaknesses=?, status='completed'
           WHERE id=?""",
        (
            now(), report["overall_score"], report["communication_score"],
            report["confidence_score"], report["technical_score"], report["verdict"],
            json.dumps(report["strengths"]), json.dumps(report["weaknesses"]), session_id,
        ),
    )
    conn.commit()
    conn.close()


def get_session(session_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM interview_sessions WHERE id = ?", (session_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_session_responses(session_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM interview_responses WHERE session_id = ? ORDER BY id ASC", (session_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_user_history(user_id):
    conn = get_connection()
    rows = conn.execute(
        """SELECT * FROM interview_sessions WHERE user_id = ? AND status = 'completed'
           ORDER BY completed_at DESC""",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_user_stats(user_id):
    history = get_user_history(user_id)
    if not history:
        return {"total_sessions": 0, "avg_score": 0, "best_score": 0, "by_mode": {}}
    total = len(history)
    avg_score = round(sum(h["overall_score"] for h in history) / total, 1)
    best_score = max(h["overall_score"] for h in history)
    by_mode = {}
    for h in history:
        by_mode.setdefault(h["mode"], []).append(h["overall_score"])
    by_mode_avg = {m: round(sum(v) / len(v), 1) for m, v in by_mode.items()}
    return {"total_sessions": total, "avg_score": avg_score, "best_score": best_score, "by_mode": by_mode_avg}
