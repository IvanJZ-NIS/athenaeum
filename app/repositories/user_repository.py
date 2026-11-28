from app.database import get_db
from app.models.user import User


class UserRepository:

    @staticmethod
    def find_by_identifier(identifier):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        query = """
            SELECT user_id, username, display_name,
                   email, password_hash, role, is_active
            FROM users
            WHERE username = %s OR email = %s
            LIMIT 1
        """

        try:
            cursor.execute(
                query,
                (identifier, identifier)
            )

            row = cursor.fetchone()

            return User(**row) if row else None

        finally:
            cursor.close()

    @staticmethod
    def find_by_id(user_id):

        db = get_db()
        cursor = db.cursor(dictionary=True)

        query = """
            SELECT user_id, username, display_name,
                   email, password_hash, role, is_active
            FROM users
            WHERE user_id = %s
        """

        try:
            cursor.execute(query, (user_id,))
            row = cursor.fetchone()

            return User(**row) if row else None

        finally:
            cursor.close()

    @staticmethod
    def create(username, display_name, email,
               password_hash, *, role="learner"):
        """Persist the account and its initial role in one transaction."""

        db = get_db()
        cursor = db.cursor()

        query = """
            INSERT INTO users (
                username,
                display_name,
                email,
                password_hash,
                role
            )
            VALUES (%s, %s, %s, %s, %s)
        """

        try:
            cursor.execute(
                query,
                (
                    username,
                    display_name,
                    email,
                    password_hash,
                    role
                )
            )

            user_id = cursor.lastrowid
            db.commit()

            return user_id

        except Exception:
            db.rollback()
            raise

        finally:
            cursor.close()
