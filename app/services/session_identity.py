import hashlib
import hmac
import json

from flask import current_app


def session_fingerprint(user):
    """Bind browser sessions to the account's current sign-in credentials."""
    identity = json.dumps([user.user_id, user.username, user.email, user.password_hash, user.role], ensure_ascii=True)
    key = current_app.secret_key
    return hmac.new(key.encode() if isinstance(key, str) else key, identity.encode(), hashlib.sha256).hexdigest()
