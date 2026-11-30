import re
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from flask import current_app

from app.database import get_db
from app.models.user import User
from app.repositories.study_repository import select, utc_now, write


COOKIE_NAME = "athenaeum_remember"


class RememberService:
    @staticmethod
    def ready():
        return bool(select("""
            SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='remember_tokens'
        """, one=True))

    @staticmethod
    def digest(token):
        if not token or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
            return None
        return sha256(token.encode("ascii")).digest()

    @staticmethod
    def restore(token):
        digest = RememberService.digest(token)
        if digest is None or not RememberService.ready():
            return None
        row = select("""
            SELECT u.user_id,u.username,u.display_name,u.email,u.password_hash,u.role,u.is_active
            FROM remember_tokens t JOIN users u USING (user_id)
            WHERE t.token_hash=%s AND t.expires_at>UTC_TIMESTAMP() AND u.role='learner'
              AND u.is_active=TRUE AND t.credential_version=UNHEX(SHA2(u.password_hash,256))
        """, (digest,), one=True)
        return User(**row) if row else None

    @staticmethod
    def replace(user, old_token, *, enabled):
        """Revoke this browser's previous token and issue a fresh token after password verification."""
        previous = RememberService.digest(old_token)
        if not (enabled or previous) or not RememberService.ready():
            return None
        db = get_db()
        try:
            account = select("""
                SELECT user_id FROM users WHERE user_id=%s AND is_active=TRUE AND role='learner'
                  AND password_hash=%s FOR UPDATE
            """, (user.user_id, user.password_hash), one=True) if enabled and user.is_learner else None
            if previous:
                write("DELETE FROM remember_tokens WHERE token_hash=%s", (previous,))
            token = None
            if account:
                write("DELETE FROM remember_tokens WHERE user_id=%s AND expires_at<=UTC_TIMESTAMP()", (user.user_id,))
                token = token_urlsafe(32)
                expires = utc_now() + timedelta(days=current_app.config["REMEMBER_ME_DAYS"])
                write("""
                    INSERT INTO remember_tokens (token_hash,user_id,credential_version,expires_at)
                    SELECT %s,user_id,UNHEX(SHA2(password_hash,256)),%s FROM users
                    WHERE user_id=%s AND is_active=TRUE AND role='learner' AND password_hash=%s
                """, (RememberService.digest(token), expires, user.user_id, user.password_hash))
            db.commit()
            return token
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def revoke(token):
        digest = RememberService.digest(token)
        if digest and RememberService.ready():
            RememberService._delete("DELETE FROM remember_tokens WHERE token_hash=%s", (digest,))

    @staticmethod
    def revoke_all(user_id):
        if RememberService.ready():
            RememberService._delete("DELETE FROM remember_tokens WHERE user_id=%s", (user_id,))

    @staticmethod
    def _delete(sql, params):
        db = get_db()
        try:
            write(sql, params)
            db.commit()
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def cookie(response, token=None):
        secure = current_app.config["SESSION_COOKIE_SECURE"]
        if token:
            response.set_cookie(COOKIE_NAME, token, max_age=current_app.config["REMEMBER_ME_DAYS"] * 86400,
                                path="/", secure=secure, httponly=True, samesite="Lax")
        else:
            response.delete_cookie(COOKIE_NAME, path="/", secure=secure, httponly=True, samesite="Lax")
        return response
