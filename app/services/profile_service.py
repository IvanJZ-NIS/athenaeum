from mysql.connector.errors import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.repositories.study_repositories import learner_transaction
from app.repositories.study_repository import select, write
from app.services.auth_service import normalize_account_fields, validate_new_password
from app.services.remember_service import RememberService


def full_name_ready():
    return bool(select("""
        SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
          AND table_name='users' AND column_name='full_name'
    """, one=True))


def profile_full_name(user_id):
    row = select("SELECT full_name FROM users WHERE user_id=%s", (user_id,), one=True)
    return row["full_name"]


def _account(user_id, identity):
    row = select("""
        SELECT username, email, password_hash FROM users WHERE user_id=%s FOR UPDATE
    """, (user_id,), one=True)
    if row["password_hash"] != identity.password_hash:
        raise ValueError("Sign in again before updating your profile.")
    return row


def _verify_password(password, password_hash):
    if not password or len(password) > 128 or not check_password_hash(password_hash, password):
        raise ValueError("Enter your correct current password.")


def _revoke_tokens(user_id):
    if RememberService.ready():
        write("DELETE FROM remember_tokens WHERE user_id=%s", (user_id,))


def update_profile(user, form):
    username, display_name, email = normalize_account_fields(
        form.get("username", ""), form.get("display_name", ""), form.get("email", "")
    )
    full_name = form.get("full_name", "").strip() if "full_name" in form else None
    if full_name and len(full_name) > 150:
        raise ValueError("Full name must contain at most 150 characters.")
    user_id = user.user_id
    try:
        with learner_transaction(user_id):
            account = _account(user_id, user)
            sensitive = (username, email) != (account["username"], account["email"])
            password_hash = account["password_hash"]
            if sensitive:
                current = form.get("current_password", "")
                _verify_password(current, password_hash)
                password_hash = generate_password_hash(current)
            if full_name is not None:
                if not full_name_ready():
                    raise ValueError("Full name becomes available after the profile migration.")
                write("UPDATE users SET full_name=%s WHERE user_id=%s", (full_name or None, user_id))
            write("""
                UPDATE users SET username=%s, display_name=%s, email=%s, password_hash=%s WHERE user_id=%s
            """, (username, display_name, email, password_hash, user_id))
            if sensitive:
                _revoke_tokens(user_id)
    except IntegrityError as error:
        if error.errno == 1062:
            raise ValueError("Username or email is already registered.") from error
        raise
    return sensitive


def change_password(user, form):
    password = form.get("new_password", "")
    validate_new_password(password, form.get("confirm_password", ""))
    with learner_transaction(user.user_id):
        account = _account(user.user_id, user)
        _verify_password(form.get("current_password", ""), account["password_hash"])
        write("UPDATE users SET password_hash=%s WHERE user_id=%s",
              (generate_password_hash(password), user.user_id))
        _revoke_tokens(user.user_id)
