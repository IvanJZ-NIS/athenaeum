from contextlib import contextmanager

from app.database import get_db
from app.repositories.study_repository import select, write


def planner_ready():
    row = select("""
        SELECT (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE()
                AND ((table_name='study_sessions' AND column_name IN ('entry_type','revision','submission_key','active_slot'))
                OR (table_name='study_session_segments' AND column_name='open_slot')
                OR (table_name='calendar_events' AND column_name='task_id')
                OR (table_name='users' AND column_name='study_timezone'))) AS columns_ready,
               (SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE()
                AND non_unique=0 AND ((table_name='study_sessions' AND index_name='uq_planner_active')
                 OR (table_name='study_session_segments' AND index_name='uq_planner_open'))) AS locks_ready
    """, one=True)
    return row["columns_ready"] == 7 and row["locks_ready"] == 2


@contextmanager
def learner_transaction(user_id):
    """Serialize planner writes for one learner, including the first timer start."""
    db = get_db()
    db.rollback()  # Authentication and form lookups may have opened a read snapshot.
    try:
        lock_learner(user_id)
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def lock_learner(user_id):
    if not select("""
        SELECT user_id FROM users WHERE user_id=%s AND role='learner' AND is_active=TRUE FOR UPDATE
    """, (user_id,), one=True):
        raise ValueError("This learner account is unavailable.")


class StudySessionRepository:
    _SESSIONS = """
        SELECT s.*, sub.name AS subject_name, a.name AS archive_name
        FROM study_sessions s
        LEFT JOIN subjects sub ON sub.user_id=s.user_id AND sub.subject_id=s.subject_id
        LEFT JOIN archives a ON a.user_id=s.user_id AND a.archive_id=s.archive_id
        WHERE s.user_id=%s
    """

    @staticmethod
    def timezone(user_id):
        return select("SELECT study_timezone FROM users WHERE user_id=%s", (user_id,), one=True)["study_timezone"]

    @staticmethod
    def set_timezone(user_id, zone):
        write("UPDATE users SET study_timezone=%s WHERE user_id=%s", (zone, user_id))

    @classmethod
    def find(cls, user_id, session_id):
        return select(cls._SESSIONS + " AND s.session_id=%s", (user_id, session_id), one=True)

    @staticmethod
    def lock(user_id, session_id):
        return select("SELECT * FROM study_sessions WHERE user_id=%s AND session_id=%s FOR UPDATE",
                      (user_id, session_id), one=True)

    @classmethod
    def current(cls, user_id):
        return select(cls._SESSIONS + " AND s.active_slot=%s", (user_id, user_id), one=True)

    @classmethod
    def recent(cls, user_id, *, limit=10, offset=0, archive_id=None):
        scope = " AND s.archive_id=%s" if archive_id is not None else ""
        params = (user_id, archive_id) if archive_id is not None else (user_id,)
        return select(cls._SESSIONS + scope + """
            AND s.status IN ('Completed','Cancelled') ORDER BY s.ended_at DESC,s.session_id DESC LIMIT %s OFFSET %s
        """, (*params, limit, offset))

    @staticmethod
    def archive_totals(user_id):
        rows = select("""
            SELECT archive_id,SUM(active_seconds) AS seconds FROM study_sessions
            WHERE user_id=%s AND status='Completed' AND archive_id IS NOT NULL GROUP BY archive_id
        """, (user_id,))
        return {row["archive_id"]: int(row["seconds"]) for row in rows}

    @classmethod
    def completed_between(cls, user_id, start, end, *, archive_id=None):
        scope = " AND s.archive_id=%s" if archive_id is not None else ""
        params = (user_id, start, end) if archive_id is None else (user_id, start, end, archive_id)
        return select(cls._SESSIONS + """
            AND s.status='Completed' AND s.ended_at>=%s AND s.started_at<%s
        """ + scope + " ORDER BY s.started_at,s.session_id", params)

    @staticmethod
    def segments(user_id, session_id):
        return select("""
            SELECT p.segment_id,p.started_at,p.ended_at FROM study_session_segments p
            JOIN study_sessions s USING (session_id)
            WHERE s.user_id=%s AND p.session_id=%s ORDER BY p.started_at,p.segment_id
        """, (user_id, session_id))

    @staticmethod
    def closed_segments_between(user_id, start, end, *, archive_id=None):
        scope = " AND s.archive_id=%s" if archive_id is not None else ""
        params = (user_id, start, end, start, end)
        if archive_id is not None:
            params += (archive_id,)
        return select("""
            SELECT p.session_id,p.started_at,p.ended_at FROM study_sessions s
            JOIN study_session_segments p USING (session_id)
            WHERE s.user_id=%s AND s.status='Completed' AND s.ended_at>=%s AND s.started_at<%s
              AND p.ended_at>%s AND p.started_at<%s
        """ + scope + " ORDER BY p.session_id,p.started_at,p.segment_id", params)

    @staticmethod
    def by_submission(user_id, key):
        return select("SELECT session_id FROM study_sessions WHERE user_id=%s AND submission_key=%s",
                      (user_id, key), one=True)

    @staticmethod
    def add(user_id, record):
        return write("""
            INSERT INTO study_sessions
                (user_id,subject_id,archive_id,title,reflection,entry_type,status,started_at,ended_at,active_seconds,submission_key)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (user_id, record["subject_id"], record["archive_id"], record["title"], record["reflection"],
              record["entry_type"], record["status"], record["started_at"], record["ended_at"],
              record["active_seconds"], record["submission_key"]))

    @staticmethod
    def add_segment(session_id, start, end=None):
        write("INSERT INTO study_session_segments (session_id,started_at,ended_at) VALUES (%s,%s,%s)",
              (session_id, start, end))

    @staticmethod
    def update_segment(segment_id, start, end):
        write("UPDATE study_session_segments SET started_at=%s,ended_at=%s WHERE segment_id=%s",
              (start, end, segment_id))

    @staticmethod
    def update_state(user_id, session_id, status, end, total, reflection):
        write("""
            UPDATE study_sessions SET status=%s,ended_at=%s,active_seconds=%s,reflection=%s,revision=revision+1
            WHERE user_id=%s AND session_id=%s
        """, (status, end, total, reflection, user_id, session_id))

    @staticmethod
    def update_completed(user_id, session_id, record):
        write("""
            UPDATE study_sessions SET subject_id=%s,archive_id=%s,title=%s,reflection=%s,
                   started_at=%s,ended_at=%s,active_seconds=%s,revision=revision+1
            WHERE user_id=%s AND session_id=%s AND status='Completed'
        """, (record["subject_id"], record["archive_id"], record["title"], record["reflection"],
              record["started_at"], record["ended_at"], record["active_seconds"], user_id, session_id))

    @staticmethod
    def delete_completed(user_id, session_id):
        write("DELETE FROM study_sessions WHERE user_id=%s AND session_id=%s AND status='Completed'", (user_id, session_id))

    @staticmethod
    def overlaps(user_id, start, end, exclude=0):
        return bool(select("""
            SELECT 1 FROM study_sessions s JOIN study_session_segments p USING (session_id)
            WHERE s.user_id=%s AND s.status<>'Cancelled' AND s.session_id<>%s
              AND p.started_at<%s AND (p.ended_at IS NULL OR p.ended_at>%s) LIMIT 1
        """, (user_id, exclude, end, start), one=True))

    @staticmethod
    def total(segments):
        return sum(int((segment["ended_at"] - segment["started_at"]).total_seconds())
                   for segment in segments if segment["ended_at"] is not None)
