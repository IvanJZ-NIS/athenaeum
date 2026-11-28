from functools import wraps

from flask import (
    session,
    g,
    redirect,
    url_for,
    abort
)

from app.repositories.user_repository import UserRepository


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

    if user_id is not None:

        user = UserRepository.find_by_id(user_id)

        if user is not None and user.is_active:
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
