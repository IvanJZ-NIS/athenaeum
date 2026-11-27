from getpass import getpass

from app import create_app
from app.database import get_db
from app.services.auth_service import AuthService

app = create_app()


def create_admin():

    username = input("Admin username: ")
    display_name = input("Display name: ")
    email = input("Admin email: ")

    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")

    with app.app_context():

        try:
            user_id = AuthService.register(
                username,
                display_name,
                email,
                password,
                confirmation
            )

        except ValueError as error:
            print(error)
            return

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("""
                UPDATE users
                SET role = 'admin'
                WHERE user_id = %s
            """, (user_id,))

            db.commit()

            print("Administrator created successfully.")

        except Exception:
            db.rollback()
            print(
                "Role assignment failed. "
                "The account remains a learner."
            )
            raise

        finally:
            cursor.close()


if __name__ == "__main__":
    create_admin()