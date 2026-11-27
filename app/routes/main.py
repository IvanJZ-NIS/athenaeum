from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    g
)

from app.utils.decorators import login_required


main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():

    if g.user is None:
        return redirect(url_for("auth.login"))

    if g.user.is_admin:
        return redirect(url_for("admin.dashboard"))

    return redirect(url_for("main.dashboard"))


@main_bp.get("/dashboard")
@login_required
def dashboard():

    if g.user.is_admin:
        return redirect(url_for("admin.dashboard"))

    return render_template(
        "dashboard.html",
        user=g.user
    )