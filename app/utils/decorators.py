from functools import wraps
from hmac import compare_digest

from flask import (
    session,
    request,
    g,
    redirect,
    url_for,
    abort
)

from app.repositories.user_repository import UserRepository
from app.services.remember_service import COOKIE_NAME, RememberService
from app.services.session_identity import session_fingerprint


def login_required(view):

    @wraps(view)
    def wrapped_view(*args, **kwargs):

        if g.user is None:
            return redirect(url_for("auth.login"))

        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):

    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):

        if not g.user.is_admin:
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view


def load_logged_in_user():
    """Reload account status and role from MySQL on authenticated requests."""

    user_id = session.get("user_id")

    g.user = None
    token = request.cookies.get(COOKIE_NAME)
    if session.get("remembered") or (user_id is None and token):
        user = RememberService.restore(token)
        if user is not None and (user_id is None or user_id == user.user_id):
            session["user_id"] = user.user_id
            session["remembered"] = True
            g.user = user
        else:
            session.clear()
            g.clear_remember = bool(token)
        return

    if user_id is not None:

        user = UserRepository.find_by_id(user_id)

        if (user is not None and user.is_active and isinstance(session.get("identity"), str)
                and compare_digest(session["identity"], session_fingerprint(user))):
            g.user = user

        else:
            session.clear()


def learner_required(view):

    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):

        if not g.user.is_learner:
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view
