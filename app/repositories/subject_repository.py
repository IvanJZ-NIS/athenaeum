from app.database import get_db
from app.models.subject import Subject


class SubjectRepository:

    @staticmethod
    def count_active(user_id):
        with get_db().cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM subjects WHERE user_id = %s AND is_archived = FALSE",
                (user_id,)
            )
            return cursor.fetchone()[0]

    @staticmethod
    def find_all(user_id, include_archived=False):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        query = """
            SELECT *
            FROM subjects
            WHERE user_id = %s
        """

        if not include_archived:
            query += " AND is_archived = FALSE"

        query += " ORDER BY name ASC"

        try:
            cursor.execute(query, (user_id,))

            rows = cursor.fetchall()

            return [Subject(**row) for row in rows]

        finally:
            cursor.close()

    @staticmethod
    def find_by_id(user_id, subject_id, *, for_update=False):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        try:
            query = """
                SELECT *
                FROM subjects
                WHERE user_id = %s
                  AND subject_id = %s
            """
            if for_update:
                query += " FOR UPDATE"
            cursor.execute(query, (user_id, subject_id))

            row = cursor.fetchone()

            return Subject(**row) if row else None

        finally:
            cursor.close()

    @staticmethod
    def create(user_id, name, description, color):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                INSERT INTO subjects (
                    user_id,
                    name,
                    description,
                    color
                )
                VALUES (%s, %s, %s, %s)
            """, (
                user_id,
                name,
                description,
                color
            ))

            subject_id = cursor.lastrowid

            db.commit()

            return subject_id

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def update(user_id, subject_id,
               name, description, color):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                UPDATE subjects
                SET name = %s,
                    description = %s,
                    color = %s
                WHERE user_id = %s
                  AND subject_id = %s
            """, (
                name,
                description,
                color,
                user_id,
                subject_id
            ))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def set_archived(user_id, subject_id, archived):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                UPDATE subjects
                SET is_archived = %s
                WHERE user_id = %s
                  AND subject_id = %s
            """, (
                archived,
                user_id,
                subject_id
            ))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()
