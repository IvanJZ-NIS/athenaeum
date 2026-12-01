import re
from secrets import token_hex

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

_UNKNOWN_ACCOUNT_HASH = generate_password_hash(token_hex(32))


def normalize_account_fields(username, display_name, email):
    username = username.strip().lower()
    display_name = display_name.strip()
    if not re.fullmatch(r"[a-z0-9_]{3,50}", username):
        raise ValueError("Username must contain 3–50 letters, numbers or underscores.")
    if not display_name or len(display_name) > 100:
        raise ValueError("Invalid display name.")
    try:
        email = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as error:
        raise ValueError("Enter a valid email address.") from error
    return username, display_name, email


def validate_new_password(password, confirm_password):
    if not 15 <= len(password) <= 128:
        raise ValueError("Password must contain 15–128 characters.")
    if password != confirm_password:
        raise ValueError("Passwords do not match.")


class AuthService:

    @staticmethod
    def register(username, display_name, email,
                 password, confirm_password):
        """Create a learner through public registration."""
        return AuthService._create_account(
            username, display_name, email, password, confirm_password, role="learner"
        )

    @staticmethod
    def provision_admin(username, display_name, email, password, confirm_password):
        """Create an administrator through the local provisioning script."""
        return AuthService._create_account(
            username, display_name, email, password, confirm_password, role="admin"
        )

    @staticmethod
    def _create_account(username, display_name, email, password, confirm_password, *, role):

        username, display_name, email = normalize_account_fields(username, display_name, email)
        validate_new_password(password, confirm_password)
        password_hash = generate_password_hash(password)

        try:
            return UserRepository.create(
                username,
                display_name,
                email,
                password_hash,
                role=role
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

        # Run the same password check for an unknown account to reduce timing leaks.
        password_hash = user.password_hash if user else _UNKNOWN_ACCOUNT_HASH
        matches = check_password_hash(password_hash, password)
        if user is None or not matches:
            raise ValueError("Invalid username or password.")

        if not user.is_active:
            raise ValueError(
                "This account is unavailable."
            )

        return user
