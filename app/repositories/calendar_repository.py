from datetime import datetime, time

from app.repositories.study_repository import select, write


class CalendarRepository:
    _EVENTS = """
        SELECT e.*, s.name AS subject_name, t.title AS task_title
        FROM calendar_events e
        LEFT JOIN subjects s ON s.user_id=e.user_id AND s.subject_id=e.subject_id
        LEFT JOIN tasks t ON t.user_id=e.user_id AND t.task_id=e.task_id
        WHERE e.user_id=%s
    """

    @classmethod
    def find(cls, user_id, event_id):
        return select(cls._EVENTS + " AND e.event_id=%s", (user_id, event_id), one=True)

    @classmethod
    def between(cls, user_id, first, end_date, start_utc, end_utc):
        # Floating all-day dates use nominal midnight. Timed events use UTC.
        return select(cls._EVENTS + """
            AND ((e.is_all_day=TRUE AND e.start_at<%s AND COALESCE(e.end_at,e.start_at)>=%s)
              OR (e.is_all_day=FALSE AND e.start_at<%s AND
                  (e.end_at>%s OR (e.end_at IS NULL AND e.start_at>=%s))))
            ORDER BY e.start_at,e.event_id
        """, (user_id, datetime.combine(end_date, time.min), datetime.combine(first, time.min),
              end_utc, start_utc, start_utc))

    @classmethod
    def reminders(cls, user_id, lower, upper, *, newest_first=False, limit=8,
                  archive_id=None, label_id=None, event_type=None, archive_labels=False):
        sql = cls._EVENTS + " AND e.is_completed=FALSE AND e.reminder_at IS NOT NULL"
        params = [user_id]
        if archive_id is not None:
            sql += " AND e.archive_id=%s"
            params.append(archive_id)
        if label_id is not None:
            sql += " AND (e.subject_id=%s"
            params.append(label_id)
            if archive_labels:
                sql += """ OR EXISTS (SELECT 1 FROM archive_labels l
                           WHERE l.user_id=e.user_id AND l.archive_id=e.archive_id AND l.subject_id=%s)"""
                params.append(label_id)
            sql += ")"
        if event_type is not None:
            sql += " AND e.event_type=%s"
            params.append(event_type)
        if lower is not None:
            sql += " AND e.reminder_at>=%s"
            params.append(lower)
        if upper is not None:
            sql += " AND e.reminder_at<%s"
            params.append(upper)
        order = " DESC" if newest_first else " ASC"
        return select(sql + " ORDER BY e.reminder_at" + order + ",e.event_id LIMIT %s", [*params, limit])

    @staticmethod
    def save(user_id, data, event_id, *, linked=False):
        values = (data["title"], data["description"], data["event_type"], data["subject_id"], data["task_id"],
                  data["start_at"], data["end_at"], data["is_all_day"], data["reminder_at"],
                  data["color"], data["is_completed"])
        if event_id is None:
            column = ",archive_id" if linked else ""
            placeholder = ",%s" if linked else ""
            return write(f"""
                INSERT INTO calendar_events (title,description,event_type,subject_id,task_id,start_at,end_at,
                    is_all_day,reminder_at,color,is_completed,user_id{column}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s{placeholder})
            """, (*values, user_id, *((data["archive_id"],) if linked else ())))
        assignment = ",archive_id=%s" if linked else ""
        write(f"""
            UPDATE calendar_events SET title=%s,description=%s,event_type=%s,subject_id=%s,task_id=%s,
                start_at=%s,end_at=%s,is_all_day=%s,reminder_at=%s,color=%s,is_completed=%s{assignment}
            WHERE user_id=%s AND event_id=%s
        """, (*values, *((data["archive_id"],) if linked else ()), user_id, event_id))
        return event_id

    @staticmethod
    def delete(user_id, event_id):
        write("DELETE FROM calendar_events WHERE user_id=%s AND event_id=%s", (user_id, event_id))

    @staticmethod
    def complete(user_id, event_id, completed):
        write("UPDATE calendar_events SET is_completed=%s WHERE user_id=%s AND event_id=%s",
              (completed, user_id, event_id))

    @staticmethod
    def dismiss(user_id, event_id):
        write("UPDATE calendar_events SET reminder_at=NULL WHERE user_id=%s AND event_id=%s",
              (user_id, event_id))
