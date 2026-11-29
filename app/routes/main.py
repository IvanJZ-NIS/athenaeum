from datetime import date

from flask import Blueprint, g, redirect, render_template, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.subject_repository import SubjectRepository
from app.repositories.task_repository import TaskRepository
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

    user_id = g.user.user_id
    today = date.today()
    statistics = TaskRepository.get_statistics(user_id, today=today)
    statistics["total_subjects"] = SubjectRepository.count_active(user_id)
    statistics["completion_rate"] = (
        round(100 * statistics["completed_tasks"] / statistics["total_tasks"])
        if statistics["total_tasks"] else 0
    )
    archive_ready = ArchiveRepository.is_ready()
    recent_archives, recent = [], []
    if archive_ready:
        statistics.update(ArchiveRepository.statistics(user_id))
        recent_archives = ArchiveRepository.find_all(user_id, limit=3)
        recent = ArchiveRepository.recent_content(user_id, limit=5)
    return render_template(
        "dashboard.html", user=g.user, statistics=statistics, archive_ready=archive_ready,
        upcoming_tasks=TaskRepository.find_upcoming(user_id, today),
        recent_archives=recent_archives, recent=recent,
    )
