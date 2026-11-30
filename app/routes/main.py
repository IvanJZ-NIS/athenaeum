from datetime import date

from flask import Blueprint, g, redirect, render_template, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import study_ready, utc_now
from app.repositories.study_repositories import StudySessionRepository, planner_ready
from app.repositories.subject_repository import SubjectRepository
from app.repositories.task_repository import TaskRepository
from app.services.planner_time import DEFAULT_ZONE, local_time, zone_for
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
    archive_ready = ArchiveRepository.is_ready()
    planner_available = archive_ready and planner_ready()
    today = (local_time(utc_now(), zone_for(StudySessionRepository.timezone(user_id) or DEFAULT_ZONE)).date()
             if planner_available else date.today())
    statistics = TaskRepository.get_statistics(user_id, today=today)
    statistics["total_subjects"] = SubjectRepository.count_active(user_id)
    statistics["completion_rate"] = (
        round(100 * statistics["completed_tasks"] / statistics["total_tasks"])
        if statistics["total_tasks"] else 0
    )
    recent_archives, recent = [], []
    study = None
    if archive_ready:
        statistics.update(ArchiveRepository.statistics(user_id))
        recent_archives = ArchiveRepository.find_all(user_id, limit=3)
        recent = ArchiveRepository.recent_content(user_id, limit=5)
        if study_ready():
            now = utc_now()
            study = {
                "counts": Cards.counts(user_id, now), "reviewed_today": Cards.reviewed_today(user_id, now),
                "available_quizzes": Quizzes.available_count(user_id),
                "recent_reviews": Cards.recent(user_id, limit=3),
                "attempts": Quizzes.attempts(user_id, limit=3),
            }
    return render_template(
        "dashboard.html", user=g.user, statistics=statistics, archive_ready=archive_ready,
        planner_available=planner_available,
        upcoming_tasks=TaskRepository.find_upcoming(user_id, today),
        recent_archives=recent_archives, recent=recent, study=study,
    ), {"Cache-Control": "private, no-store"}
