from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    g,
)

from app.services.auth_service import AuthService
from app.services.profile_service import change_password, full_name_ready, profile_full_name, update_profile
from app.services.remember_service import COOKIE_NAME, RememberService
from app.services.session_identity import session_fingerprint
from app.utils.decorators import learner_required


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth"
)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        try:
            AuthService.register(
                username=request.form.get("username", ""),
                display_name=request.form.get("display_name", ""),
                email=request.form.get("email", ""),
                password=request.form.get("password", ""),
                confirm_password=request.form.get(
                    "confirm_password", ""
                )
            )

        except ValueError as error:
            flash(str(error), "error")
            return render_template("register.html"), 400

        flash(
            "Your sanctuary has been created. Please log in.",
            "success"
        )

        return redirect(url_for("auth.login"))

    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        try:
            user = AuthService.authenticate(
                request.form.get("identifier", ""),
                request.form.get("password", "")
            )

        except ValueError as error:
            flash(str(error), "error")
            return render_template("login.html"), 401

        session.clear()
        session["user_id"] = user.user_id
        session["identity"] = session_fingerprint(user)
        previous = request.cookies.get(COOKIE_NAME)
        enabled = user.is_learner and request.form.get("remember") == "yes"
        token = RememberService.replace(user, previous, enabled=enabled)
        if enabled and not token:
            flash("This device could not be remembered. Check the database setup.", "error")
        g.clear_remember = False
        response = redirect(url_for("admin.dashboard" if user.is_admin else "main.dashboard"))
        return RememberService.cookie(response, token) if token or previous else response

    return render_template("login.html")


@auth_bp.post("/logout")
def logout():

    token = request.cookies.get(COOKIE_NAME)
    RememberService.revoke(token)
    session.clear()

    flash(
        "You have safely left your sanctuary.",
        "success"
    )

    return RememberService.cookie(redirect(url_for("auth.login"))) if token else redirect(url_for("auth.login"))


@auth_bp.get("/settings")
@learner_required
def settings():
    return redirect(url_for("auth.profile", _anchor="preferences"))


def _profile_page(status=200):
    ready = full_name_ready()
    return render_template("profile.html", full_name_ready=ready,
                           full_name=profile_full_name(g.user.user_id) if ready else None), status, {
                               "Cache-Control": "private, no-store"
                           }


def _sign_in_again(message):
    session.clear()
    flash(message, "success")
    return RememberService.cookie(redirect(url_for("auth.login")))


@auth_bp.route("/profile", methods=["GET", "POST"])
@learner_required
def profile():
    if request.method == "POST":
        try:
            sensitive = update_profile(g.user, request.form)
        except ValueError as error:
            flash(str(error), "error")
            return _profile_page(400)
        if sensitive:
            return _sign_in_again("Sign-in details updated. Please sign in again.")
        flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))
    return _profile_page()


@auth_bp.post("/profile/password")
@learner_required
def password():
    try:
        change_password(g.user, request.form)
    except ValueError as error:
        flash(str(error), "error")
        return _profile_page(400)
    return _sign_in_again("Password updated and remembered devices revoked. Please sign in again.")


@auth_bp.post("/forget-devices")
@learner_required
def forget_devices():
    RememberService.revoke_all(g.user.user_id)
    endpoint = "auth.settings"
    if session.get("remembered"):
        session.clear()
        endpoint = "auth.login"
    flash("Remembered device access revoked.", "success")
    return RememberService.cookie(redirect(url_for(endpoint)))
