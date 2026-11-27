from app.database import get_db


class RequestRepository:

    @staticmethod
    def create(user_id, category, subject, description):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                INSERT INTO support_requests (
                    user_id, category,
                    subject, description
                )
                VALUES (%s, %s, %s, %s)
            """, (
                user_id,
                category,
                subject,
                description
            ))

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()

    @staticmethod
    def find_by_user(user_id):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT *
                FROM support_requests
                WHERE user_id = %s
                ORDER BY created_at DESC
            """, (user_id,))

            return cursor.fetchall()

        finally:
            cursor.close()

    @staticmethod
    def find_all():

        db = get_db()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT
                    r.*,
                    u.username,
                    u.display_name
                FROM support_requests r
                JOIN users u
                    ON r.user_id = u.user_id
                ORDER BY
                    FIELD(
                        r.status,
                        'Pending',
                        'In Review',
                        'Resolved'
                    ),
                    r.created_at DESC
            """)

            return cursor.fetchall()

        finally:
            cursor.close()

    @staticmethod
    def review(request_id, admin_id, status, response):

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                UPDATE support_requests
                SET status = %s,
                    admin_response = %s,
                    reviewed_by = %s,
                    reviewed_at = NOW()
                WHERE request_id = %s
                  AND status IN ('Pending', 'In Review')
            """, (
                status,
                response,
                admin_id,
                request_id
            ))

            updated = cursor.rowcount
            db.commit()

            return updated

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()