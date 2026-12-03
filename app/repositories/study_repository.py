from datetime import datetime, timezone

from app.database import get_db
from flask import g


def has_column(table, column):
    if "schema_columns" not in g:
        g.schema_columns = {}
    key = (table, column)
    if key not in g.schema_columns:
        g.schema_columns[key] = bool(select("""
            SELECT 1 FROM information_schema.columns
            WHERE table_schema=DATABASE() AND table_name=%s AND column_name=%s
        """, key, one=True))
    return g.schema_columns[key]


def utc_now():
    """Use timezone-naive UTC for MySQL DATETIME values."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def select(sql, params=(), *, one=False):
    with get_db().cursor(dictionary=True) as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone() if one else cursor.fetchall()


def write(sql, params):
    """Execute inside the caller's transaction and return the inserted ID."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid


def study_ready():
    row = select("""
        SELECT COUNT(*) AS tables_ready
        FROM information_schema.tables
        WHERE table_schema=DATABASE() AND table_name IN (
            'flashcard_decks', 'flashcards', 'flashcard_review_logs', 'quizzes',
            'quiz_questions', 'quiz_attempts', 'quiz_attempt_answers'
        )
    """, one=True)
    if row["tables_ready"] != 7:
        return False
    row = select("""
        SELECT COUNT(DISTINCT column_name) AS columns_ready
        FROM information_schema.columns WHERE table_schema=DATABASE()
        AND ((table_name='flashcards' AND column_name IN ('revision', 'source_snapshot'))
             OR (table_name='flashcard_review_logs' AND column_name='session_key'))
    """, one=True)
    return row["columns_ready"] == 3
