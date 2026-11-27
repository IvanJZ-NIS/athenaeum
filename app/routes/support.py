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

from app.utils.decorators import login_required
from app.repositories.request_repository import RequestRepository


support_bp = Blueprint(
    "support",
    __name__,
    url_prefix="/support"
)


@support_bp.route("/", methods=["GET", "POST"])
@login_required
def index():

    if not g.user.is_learner:
        abort(403)

    if request.method == "POST":

        category = request.form.get("category", "")
        subject = request.form.get("subject", "").strip()
        description = request.form.get(
            "description", ""
        ).strip()

        allowed_categories = {
            "Technical Issue",
            "Feature Suggestion",
            "Account Assistance",
            "General Support"
        }

        if category not in allowed_categories:
            flash("Invalid request category.", "error")

        elif not subject or len(subject) > 150:
            flash("Invalid request subject.", "error")

        elif not description or len(description) > 5000:
            flash("Invalid request description.", "error")

        else:
            RequestRepository.create(
                g.user.user_id,
                category,
                subject,
                description
            )

            flash("Your request has been submitted.", "success")

        return redirect(url_for("support.index"))

    requests = RequestRepository.find_by_user(
        g.user.user_id
    )

    return render_template(
        "support/index.html",
        requests=requests
    )