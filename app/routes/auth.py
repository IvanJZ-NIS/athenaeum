from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

from app.services.auth_service import AuthService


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

        if user.is_admin:
            return redirect(
                url_for("admin.dashboard")
            )

        return redirect(
            url_for("main.dashboard")
        )

    return render_template("login.html")


@auth_bp.post("/logout")
def logout():

    session.clear()

    flash(
        "You have safely left your sanctuary.",
        "success"
    )

    return redirect(url_for("auth.login"))