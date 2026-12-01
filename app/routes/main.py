from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from app.services.dashboard_service import DashboardService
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
    try:
        desk = DashboardService.build(g.user.user_id, request.args)
    except ValueError as error:
        abort(400, description=str(error))
    return render_template("dashboard.html", user=g.user, **desk), {
        "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer",
    }
