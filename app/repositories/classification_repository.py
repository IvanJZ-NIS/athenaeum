from app.repositories.study_repository import select, write


def classifications_ready():
    return bool(select("""
        SELECT (SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()
            AND table_name IN ('archive_labels','study_session_labels')) = 2
          AND EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
            AND table_name='study_sessions' AND column_name='classifications_recorded') AS ready
    """, one=True)["ready"])


def planner_links_ready():
    return select("""
        SELECT COUNT(*) AS total FROM information_schema.columns WHERE table_schema=DATABASE()
        AND ((table_name IN ('tasks','calendar_events') AND column_name='archive_id')
            OR (table_name='calendar_events' AND column_name='event_type' AND column_type LIKE %s))
    """, ("%Scheduled Study%",), one=True)["total"] == 3


class ClassificationRepository:
    @staticmethod
    def archives(user_id, archive_ids, *, lock=False):
        if not archive_ids:
            return {}
        placeholders = ", ".join(["%s"] * len(archive_ids))
        rows = select("""
            SELECT l.archive_id, s.subject_id, s.name, s.color, s.is_archived
            FROM archive_labels l JOIN subjects s USING (user_id,subject_id)
            WHERE l.user_id=%s AND l.archive_id IN (""" + placeholders + ") ORDER BY s.name,s.subject_id"
                      + (" FOR SHARE OF l" if lock else ""),
                      (user_id, *archive_ids))
        result = {}
        for row in rows:
            result.setdefault(row["archive_id"], []).append(row)
        return result

    @staticmethod
    def replace_archive(user_id, archive_id, labels):
        write("DELETE FROM archive_labels WHERE user_id=%s AND archive_id=%s", (user_id, archive_id))
        for label in sorted(labels):
            write("INSERT INTO archive_labels (user_id,archive_id,subject_id) VALUES (%s,%s,%s)",
                  (user_id, archive_id, label))

    @staticmethod
    def snapshot(user_id, session_id, labels):
        for label in sorted(labels):
            write("INSERT INTO study_session_labels (user_id,session_id,subject_id) VALUES (%s,%s,%s)",
                  (user_id, session_id, label))
        write("""
            UPDATE study_sessions SET classifications_recorded=TRUE, updated_at=updated_at
            WHERE user_id=%s AND session_id=%s
        """, (user_id, session_id))

    @staticmethod
    def session_labels(user_id, session_id):
        return select("""
            SELECT s.subject_id, s.name, s.color FROM study_session_labels l
            JOIN subjects s USING (user_id,subject_id) WHERE l.user_id=%s AND l.session_id=%s
            ORDER BY s.name,s.subject_id
        """, (user_id, session_id))

    @staticmethod
    def labels_for_sessions(user_id, session_ids):
        if not session_ids:
            return {}
        placeholders = ", ".join(["%s"] * len(session_ids))
        rows = select("""
            SELECT l.session_id,s.subject_id,s.name FROM study_session_labels l
            JOIN subjects s USING (user_id,subject_id) WHERE l.user_id=%s AND l.session_id IN ("""
            + placeholders + ")", (user_id, *session_ids))
        result = {}
        for row in rows:
            result.setdefault(row["session_id"], []).append(row)
        return result
