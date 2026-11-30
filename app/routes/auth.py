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
from app.services.remember_service import COOKIE_NAME, RememberService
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
    return render_template("settings.html"), {"Cache-Control": "private, no-store"}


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
