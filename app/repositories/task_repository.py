from datetime import date

from app.database import get_db
from app.models.task import Task


class TaskRepository:

    _TASKS_WITH_SUBJECT = """
        SELECT t.*, s.name AS subject_name
        FROM tasks t
        LEFT JOIN subjects s ON t.subject_id = s.subject_id AND t.user_id = s.user_id
        WHERE t.user_id = %s
    """

    @staticmethod
    def find_deadlines(user_id, first, last):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(TaskRepository._TASKS_WITH_SUBJECT + """
                AND t.due_date BETWEEN %s AND %s ORDER BY t.due_date,t.task_id
            """, (user_id, first, last))
            return [Task(**row) for row in cursor.fetchall()]

    @staticmethod
    def find_all(user_id, status=None):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        query = TaskRepository._TASKS_WITH_SUBJECT

        params = [user_id]

        if status:
            query += " AND t.status = %s"
            params.append(status)

        query += """
            ORDER BY
                CASE WHEN t.status = 'Completed'
                    THEN 1 ELSE 0 END,
                t.due_date IS NULL,
                t.due_date ASC,
                FIELD(t.priority, 'High', 'Medium', 'Low'),
                t.created_at DESC
        """

        try:
            cursor.execute(query, tuple(params))

            return [
                Task(**row)
                for row in cursor.fetchall()
            ]

        finally:
            cursor.close()

    @staticmethod
    def find_upcoming(user_id, today):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(TaskRepository._TASKS_WITH_SUBJECT + """
                AND t.status != 'Completed' AND t.due_date >= %s
                ORDER BY t.due_date, FIELD(t.priority, 'High', 'Medium', 'Low'), t.task_id
                LIMIT 5
            """, (user_id, today))
            return [Task(**row) for row in cursor.fetchall()]

    @staticmethod
    def outstanding(user_id, today, end):
        """Keep a long overdue list from crowding out imminent deadlines."""
        base = TaskRepository._TASKS_WITH_SUBJECT + " AND t.status<>'Completed'"
        order = " ORDER BY t.due_date,FIELD(t.priority,'High','Medium','Low'),t.task_id LIMIT 4"
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(base + " AND t.due_date<%s" + order, (user_id, today))
            overdue = [Task(**row) for row in cursor.fetchall()]
            cursor.execute(base + " AND t.due_date BETWEEN %s AND %s" + order, (user_id, today, end))
            return overdue + [Task(**row) for row in cursor.fetchall()]

    @staticmethod
    def find_by_id(user_id, task_id, *, for_update=False):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        try:
            query = """
                SELECT *
                FROM tasks
                WHERE user_id = %s
                  AND task_id = %s
            """
            if for_update:
                query += " FOR UPDATE"
            cursor.execute(query, (user_id, task_id))

            row = cursor.fetchone()

            return Task(**row) if row else None

        finally:
            cursor.close()

    @staticmethod
    def create(user_id, subject_id, title,
               description, priority, due_date, *, archive_id=None, linked=False):

        db = get_db()
        cursor = db.cursor()

        try:
            column = ", archive_id" if linked else ""
            value = ", %s" if linked else ""
            cursor.execute(f"""
                INSERT INTO tasks (
                    user_id,
                    subject_id,
                    title,
                    description,
                    priority,
                    due_date{column}
                )
                VALUES (%s, %s, %s, %s, %s, %s{value})
            """, (
                user_id,
                subject_id,
                title,
                description,
                priority,
                due_date, *((archive_id,) if linked else ())
            ))

            task_id = cursor.lastrowid

            db.commit()

            return task_id

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def update(user_id, task_id, subject_id,
               title, description, priority, due_date, *, archive_id=None, linked=False):

        db = get_db()
        cursor = db.cursor()

        try:
            assignment = ", archive_id = %s" if linked else ""
            cursor.execute(f"""
                UPDATE tasks
                SET subject_id = %s,
                    title = %s,
                    description = %s,
                    priority = %s,
                    due_date = %s{assignment}
                WHERE user_id = %s
                  AND task_id = %s
            """, (
                subject_id,
                title,
                description,
                priority,
                due_date, *((archive_id,) if linked else ()),
                user_id,
                task_id
            ))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def update_status(user_id, task_id, status):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                UPDATE tasks
                SET completed_at = CASE
                    WHEN %s = 'Completed'
                    THEN COALESCE(completed_at, NOW())
                    ELSE NULL
                END,
                status = %s
                WHERE user_id = %s
                  AND task_id = %s
            """, (
                status,
                status,
                user_id,
                task_id
            ))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def delete(user_id, task_id):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                DELETE FROM tasks
                WHERE user_id = %s
                  AND task_id = %s
            """, (user_id, task_id))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def get_statistics(user_id, *, today=None):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_tasks,

                    COUNT(CASE
                        WHEN status = 'Pending'
                        THEN 1
                    END) AS pending_tasks,

                    COUNT(CASE
                        WHEN status = 'In Progress'
                        THEN 1
                    END) AS in_progress_tasks,

                    COUNT(CASE
                        WHEN status = 'Completed'
                        THEN 1
                    END) AS completed_tasks,

                    COUNT(CASE
                        WHEN due_date < %s
                        AND status != 'Completed'
                        THEN 1
                    END) AS overdue_tasks

                FROM tasks
                WHERE user_id = %s
            """, (today or date.today(), user_id))

            return cursor.fetchone()

        finally:
            cursor.close()
