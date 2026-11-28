from datetime import date

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    g
)
from app.repositories.subject_repository import (
    SubjectRepository
)

from app.repositories.task_repository import (
    TaskRepository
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
    """Read the learner's summary and the next five unfinished deadlines."""

    if g.user.is_admin:
        return redirect(url_for("admin.dashboard"))

    user_id = g.user.user_id
    today = date.today()

    statistics = TaskRepository.get_statistics(user_id, today=today)
    statistics["total_subjects"] = SubjectRepository.count_active(user_id)
    upcoming_tasks = TaskRepository.find_upcoming(user_id, today)

    statistics["completion_rate"] = (
        round(
            statistics["completed_tasks"]
            / statistics["total_tasks"] * 100
        )
        if statistics["total_tasks"] > 0
        else 0
    )

    return render_template(
        "dashboard.html",
        user=g.user,
        statistics=statistics,
        upcoming_tasks=upcoming_tasks
    )
