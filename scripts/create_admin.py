from getpass import getpass

from app import create_app
from app.services.auth_service import AuthService


def create_admin():
    """Read credentials locally and save the administrator in a single insert."""
    app = create_app()

    username = input("Admin username: ")
    display_name = input("Display name: ")
    email = input("Admin email: ")

    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")

    with app.app_context():

        try:
            AuthService.provision_admin(
                username,
                display_name,
                email,
                password,
                confirmation
            )

        except ValueError as error:
            print(error)
            return 1

    print("Administrator created successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(create_admin())
