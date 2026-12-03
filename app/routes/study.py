from datetime import timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from app.repositories.quote_repository import curated_quotes
from app.services.quote_service import QuoteService

from app.models.study_session import clock_now
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import ClassificationRepository, classifications_ready
from app.repositories.study_repositories import StudySessionRepository as Sessions
from app.repositories.subject_repository import SubjectRepository
from app.routes.planner_access import planner_access
from app.routes.entry_dialog import form_saved, fragment_requested
from app.routes.archive_access import owned_archive
from app.services.planner_time import duration_label, local_time
from app.services.study_analytics_service import StudyAnalyticsService
from app.services.study_service import StudyService
from app.services.study_timer import SessionStatus


study_bp = Blueprint("study", __name__, url_prefix="/study")


def _owned(session_id):
    record = Sessions.find(g.user.user_id, session_id)
    if record is None:
        abort(404)
    return record


def _choices(record=None):
    record = record or {}
    user_id = g.user.user_id
    subjects = [item for item in SubjectRepository.find_all(user_id, include_archived=True)
                if not item.is_archived or item.subject_id == record.get("subject_id")]
    archives = ArchiveRepository.find_all(user_id)
    if record.get("archive_id") and not any(item.archive_id == record["archive_id"] for item in archives):
        archived = ArchiveRepository.find_by_id(user_id, record["archive_id"])
        if archived:
            archives.append(archived)
    return {"subjects": subjects, "archives": archives}


def _revision():
    revision = request.form.get("revision", type=int)
    if revision is None or not 0 <= revision <= 2**64 - 1:
        abort(400)
    return revision


def _tracker(draft=None, status=200):
    user_id = g.user.user_id
    zone = g.planner_zone
    now = clock_now()
    current, elapsed = timer_state(user_id, now)
    today = local_time(now, zone).date()
    days = StudyAnalyticsService.daily(user_id, today - timedelta(days=6), today, zone)
    return render_template("planner/index.html", zone=zone, today=days[today],
                           reflection=QuoteService.select_daily_quote(curated_quotes(), today=today, theme="intention"),
                           weekly=StudyAnalyticsService.summarize(days), current=current,
                           elapsed=elapsed, duration_label=duration_label,
                           recent=Sessions.recent(user_id, limit=5),
                           draft=draft or {}, submission=StudyService.start_token(user_id),
                           **_choices()), status


def timer_state(user_id, now):
    current = Sessions.current(user_id)
    elapsed = 0
    if current:
        elapsed = current["active_seconds"]
        if current["status"] == SessionStatus.RUNNING:
            segments = Sessions.segments(user_id, current["session_id"])
            if segments and segments[-1]["ended_at"] is None:
                elapsed += max(0, int((now - segments[-1]["started_at"]).total_seconds()))
    return current, elapsed


def archive_tracker(archive, zone, labels):
    user_id = g.user.user_id
    now = clock_now()
    current, elapsed = timer_state(user_id, now)
    today = local_time(now, zone).date()
    dates = StudyAnalyticsService.daily(user_id, today - timedelta(days=6), today, zone,
                                       archive_id=archive.archive_id)
    return {"current": current, "elapsed": elapsed, "archive_study": StudyAnalyticsService.summarize(dates),
            "recent": Sessions.recent(user_id, limit=5, archive_id=archive.archive_id), "zone": zone,
            "active_labels": [label for label in labels if not label["is_archived"]],
            "submission": StudyService.start_token(user_id)}


@study_bp.get("/")
@planner_access
def index():
    return _tracker()


@study_bp.post("/start")
@planner_access
def start():
    try:
        StudyService.create(g.user.user_id, request.form)
    except ValueError as error:
        flash(str(error), "error")
        return _tracker(request.form, 400)
    return redirect(url_for("study.index"))


@study_bp.post("/archive/<int:archive_id>/start")
@planner_access
def archive_start(archive_id):
    archive = owned_archive(archive_id)
    if archive.is_archived:
        abort(409)
    try:
        StudyService.create(g.user.user_id, request.form, archive_id=archive_id)
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("archives.detail", archive_id=archive_id, section="study"))


@study_bp.post("/<int:session_id>/<action>")
@planner_access
def transition(session_id, action):
    targets = {"pause": SessionStatus.PAUSED, "resume": SessionStatus.RUNNING,
               "finish": SessionStatus.COMPLETED, "cancel": SessionStatus.CANCELLED}
    if action not in targets:
        abort(404)
    record = _owned(session_id)
    archive_id = record["archive_id"] if request.form.get("return_archive") == "yes" else None
    tracker_url = (url_for("archives.detail", archive_id=archive_id, section="study")
                   if archive_id else url_for("study.index"))
    if action == "cancel" and request.form.get("confirm") != "yes":
        abort(400, description="Confirm cancellation first.")
    try:
        status = StudyService.transition(g.user.user_id, session_id, _revision(), targets[action])
    except ValueError as error:
        flash(str(error), "error")
        return redirect(tracker_url)
    if status in (SessionStatus.COMPLETED, SessionStatus.CANCELLED):
        return redirect(url_for("study.detail", session_id=session_id))
    return redirect(tracker_url)


@study_bp.get("/history")
@planner_access
def history():
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 100000:
        abort(404)
    rows = Sessions.recent(g.user.user_id, limit=21, offset=(page - 1) * 20)
    return render_template("planner/history.html", recent=rows[:20], next_page=len(rows) > 20,
                           page=page, zone=g.planner_zone)


@study_bp.get("/<int:session_id>")
@planner_access
def detail(session_id):
    record = _owned(session_id)
    labels = ClassificationRepository.session_labels(g.user.user_id, session_id) if classifications_ready() else []
    return render_template("planner/detail.html", record=record, zone=g.planner_zone,
                           segments=Sessions.segments(g.user.user_id, session_id), session_labels=labels)


@study_bp.post("/<int:session_id>/reflection")
@planner_access
def reflection(session_id):
    _owned(session_id)
    try:
        StudyService.save_reflection(g.user.user_id, session_id, _revision(), request.form.get("reflection"))
        flash("Reflection saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("study.detail", session_id=session_id, _anchor="session-reflection"))


@study_bp.route("/manual", methods=["GET", "POST"])
@study_bp.route("/<int:session_id>/edit", methods=["GET", "POST"])
@planner_access
def edit(session_id=None):
    record = _owned(session_id) if session_id is not None else None
    if record and record["status"] != SessionStatus.COMPLETED:
        abort(409, description="Only completed records can be corrected.")
    user_id, zone = g.user.user_id, g.planner_zone
    draft = dict(record or {})
    if record:
        for field in ("started_at", "ended_at"):
            draft[field] = local_time(record[field], zone).strftime("%Y-%m-%dT%H:%M:%S")
    submission = StudyService.start_token(user_id, manual=True)
    response_status = 200
    if request.method == "POST":
        try:
            if record:
                StudyService.correct(user_id, session_id, _revision(), request.form, zone)
            else:
                session_id = StudyService.create(user_id, request.form, zone=zone, manual=True)
        except ValueError as error:
            flash(str(error), "error")
            draft = request.form
            submission = request.form.get("submission") or submission
            response_status = 400
        else:
            if record is None and fragment_requested():
                flash("Study record saved.", "success")
                return form_saved()
            return redirect(url_for("study.detail", session_id=session_id))
    return render_template("planner/manual_entry.html", record=record, draft=draft, zone=zone,
                           submission=submission, dialog=record is None and fragment_requested(), **_choices(record)), response_status


@study_bp.post("/<int:session_id>/delete")
@planner_access
def delete(session_id):
    _owned(session_id)
    if request.form.get("confirm") != "yes":
        abort(400, description="Confirm deletion first.")
    try:
        StudyService.delete(g.user.user_id, session_id, _revision())
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("study.detail", session_id=session_id))
    return redirect(url_for("study.history"))
