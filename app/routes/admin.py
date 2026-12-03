from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    g,
    abort
)

from app.utils.decorators import admin_required
from app.repositories.request_repository import RequestRepository
from app.repositories.study_repository import select


admin_bp = Blueprint(
    "admin",
    __name__,
    url_prefix="/admin"
)


@admin_bp.get("/dashboard")
@admin_required
def dashboard():

    requests = RequestRepository.find_all()

    statistics = {
        "total": len(requests),

        "pending": sum(
            r["status"] == "Pending"
            for r in requests
        ),

        "in_review": sum(
            r["status"] == "In Review"
            for r in requests
        ),

        "resolved": sum(
            r["status"] == "Resolved"
            for r in requests
        )
    }

    return render_template(
        "admin/dashboard.html",
        requests=requests,
        statistics=statistics,
        accounts=select("SELECT role,is_active,COUNT(*) AS total FROM users GROUP BY role,is_active"),
        learners=select("""
            SELECT username,display_name,is_active FROM users WHERE role='learner'
            ORDER BY user_id DESC LIMIT 25
        """),
    ), {"Cache-Control": "private, no-store"}


@admin_bp.post("/requests/<int:request_id>/review")
@admin_required
def review_request(request_id):

    status = request.form.get("status", "")
    response = request.form.get("response", "").strip()

    if status not in {"In Review", "Resolved"}:
        abort(400)

    if len(response) > 5000:
        abort(400)

    if status == "Resolved" and not response:

        flash(
            "Provide a response before resolving a request.",
            "error"
        )

        return redirect(url_for("admin.dashboard"))

    updated = RequestRepository.review(
        request_id=request_id,
        admin_id=g.user.user_id,
        status=status,
        response=response
    )

    if updated:
        flash("Request updated successfully.", "success")

    else:
        flash(
            "Request was not found or is already resolved.",
            "error"
        )

    return redirect(url_for("admin.dashboard"))
