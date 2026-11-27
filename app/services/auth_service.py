import re

from email_validator import (
    validate_email,
    EmailNotValidError
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from mysql.connector.errors import IntegrityError
from app.repositories.user_repository import UserRepository


class AuthService:

    @staticmethod
    def register(username, display_name, email,
                 password, confirm_password):

        username = username.strip().lower()
        display_name = display_name.strip()
        email = email.strip()

        if not re.fullmatch(
            r"[a-z0-9_]{3,50}", username
        ):
            raise ValueError(
                "Username must contain 3–50 letters, "
                "numbers or underscores."
            )

        if not display_name or len(display_name) > 100:
            raise ValueError("Invalid display name.")

        try:
            email = validate_email(
                email,
                check_deliverability=False
            ).normalized.lower()

        except EmailNotValidError:
            raise ValueError("Enter a valid email address.")

        if len(password) < 15 or len(password) > 128:
            raise ValueError(
                "Password must contain 15–128 characters."
            )

        if password != confirm_password:
            raise ValueError("Passwords do not match.")

        password_hash = generate_password_hash(password)

        try:
            return UserRepository.create(
                username,
                display_name,
                email,
                password_hash
            )

        except IntegrityError as error:

            if error.errno == 1062:
                raise ValueError(
                    "Username or email is already registered."
                ) from error

            raise

    @staticmethod
    def authenticate(identifier, password):

        identifier = identifier.strip().lower()

        if not identifier or not password:
            raise ValueError("Invalid username or password.")

        if len(identifier) > 254 or len(password) > 128:
            raise ValueError("Invalid username or password.")

        user = UserRepository.find_by_identifier(identifier)

        if user is None:
            raise ValueError("Invalid username or password.")

        if not check_password_hash(
            user.password_hash,
            password
        ):
            raise ValueError("Invalid username or password.")

        if not user.is_active:
            raise ValueError(
                "This account is unavailable."
            )

        return user