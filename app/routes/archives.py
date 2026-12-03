from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import ClassificationRepository, classifications_ready, planner_links_ready
from app.repositories.study_repositories import StudySessionRepository, planner_ready
from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import study_ready, utc_now
from app.repositories.material_repository import MaterialRepository
from app.repositories.note_repository import NoteRepository
from app.repositories.quote_repository import curated_quotes
from app.repositories.subject_repository import SubjectRepository
from app.repositories.summary_repository import SummaryRepository
from app.routes.archive_access import archive_access, owned_archive
from app.routes.calendar import planner_context
from app.routes.dialectics import recollection_context
from app.routes.entry_dialog import form_saved, fragment_requested
from app.routes.study import archive_tracker
from app.routes.subjects import labels_page
from app.services.archive_service import ArchiveService
from app.services.planner_time import optional_id, zone_for
from app.services.quote_service import QuoteService
from app.utils.decorators import learner_required


archives_bp = Blueprint("archives", __name__, url_prefix="/archives")
SECTIONS = {
    "overview": "Overview", "documents": "Documents & Modules", "notes": "Notes & Folios",
    "flashcards": "Flashcards", "quizzes": "Quizzes",
    "study": "Study", "planner": "Planner",
}


def archive_reflection():
    return QuoteService.select_daily_quote(curated_quotes(), theme="knowledge")


@archives_bp.get("/")
@archive_access
def index():
    archived = request.args.get("view") == "archived"
    search = request.args.get("q", "").strip()
    if len(search) > 150:
        abort(400)
    user_id = g.user.user_id
    ready = classifications_ready()
    try:
        label_id = optional_id(request.args.get("label_id")) if ready else None
    except ValueError as error:
        abort(400, description=str(error))
    if label_id is not None and not SubjectRepository.find_by_id(user_id, label_id):
        abort(404)
    recall_ready = study_ready()
    folders = ArchiveRepository.find_all(user_id, archived=archived, search=search,
                                         include_study=recall_ready, label_id=label_id)
    tags = ClassificationRepository.archives(user_id, [folder.archive_id for folder in folders]) if ready else {}
    tracker_ready = planner_ready()
    study_seconds = StudySessionRepository.archive_totals(user_id) if tracker_ready else {}
    return render_template("archives/index.html", archives=folders, archived=archived, search=search,
                           classifications=SubjectRepository.find_all(user_id, include_archived=True) if ready else [],
                           tags=tags, label_id=label_id, study_seconds=study_seconds, recall_ready=recall_ready,
                           recollection=recollection_context(user_id) if recall_ready else {},
                           reflection=archive_reflection())


@archives_bp.get("/labels")
@learner_required
def labels():
    return labels_page(), {"Cache-Control": "private, no-store"}


@archives_bp.get("/<int:archive_id>", defaults={"section": "overview"})
@archives_bp.get("/<int:archive_id>/<section>")
@archive_access
def detail(archive_id, section):
    if section == "summaries":
        owned_archive(archive_id)
        return redirect(url_for("archives.detail", archive_id=archive_id, section="documents"))
    if section not in SECTIONS:
        abort(404)
    archive = owned_archive(archive_id)
    user_id = g.user.user_id
    ready = classifications_ready()
    tags = ClassificationRepository.archives(user_id, [archive_id]).get(archive_id, []) if ready else []
    tracker_ready = planner_ready()
    context = {"recall_ready": study_ready(), "tags": tags, "reflection": archive_reflection()}
    if section == "overview":
        context["recent"] = ArchiveRepository.recent_content(user_id, archive_id=archive_id)
        if context["recall_ready"] and not archive.is_archived:
            context["study_counts"] = Cards.counts(user_id, utc_now(), archive_id=archive_id)
            context["available_quizzes"] = Quizzes.available_count(user_id, archive_id)
    elif section == "flashcards" and context["recall_ready"]:
        context["decks"] = Cards.decks(user_id, archive_id)
    elif section == "quizzes" and context["recall_ready"]:
        context["quizzes"] = Quizzes.quizzes(user_id, archive_id)
    elif section == "documents":
        context["documents"] = MaterialRepository.find_all(user_id, archive_id)
        context["summaries"] = {item["material_id"]: item for item in SummaryRepository.find_all(user_id, archive_id)}
    elif section == "notes":
        search = request.args.get("q", "").strip()
        if len(search) > 150:
            abort(400)
        context.update(search=search, notes=NoteRepository.find_all(user_id, archive_id, search))
    elif section in ("study", "planner"):
        context["tracker_ready"] = tracker_ready
        context["archive_planner_ready"] = tracker_ready and planner_links_ready()
        if tracker_ready and (section == "study" or context["archive_planner_ready"]):
            zone = zone_for()
            context.update(archive_tracker(archive, zone, tags) if section == "study" else planner_context(zone, archive))
    return render_template("archives/detail.html", archive=archive, sections=SECTIONS, section=section, **context)


@archives_bp.route("/create", methods=["GET", "POST"])
@archives_bp.route("/<int:archive_id>/edit", methods=["GET", "POST"])
@archive_access
def edit(archive_id=None):
    archive = owned_archive(archive_id) if archive_id is not None else None
    user_id = g.user.user_id
    ready = classifications_ready()
    tags = ClassificationRepository.archives(user_id, [archive_id]).get(archive_id, []) if ready and archive else []
    current_labels = {item["subject_id"] for item in tags}
    status = 200
    if request.method == "POST":
        try:
            archive_id = ArchiveService.save(
                user_id, name=request.form.get("name", ""), description=request.form.get("description", ""),
                color=request.form.get("custom_color", "").strip() or request.form.get("color", ""),
                subject_id=request.form.get("subject_id", ""), archive=archive,
                label_ids=request.form.getlist("label_id") if ready and "edit_labels" in request.form else None,
            )
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Archive saved.", "success")
            if fragment_requested():
                return form_saved(location="archives.index" if archive is None else None)
            return redirect(url_for("archives.detail", archive_id=archive_id))
    subjects = [
        subject for subject in SubjectRepository.find_all(user_id, include_archived=True)
        if not subject.is_archived or subject.subject_id in current_labels
        or (archive and archive.subject_id == subject.subject_id)
    ]
    return render_template("archives/form.html", archive=archive, presets=ArchiveService.COLORS, subjects=subjects,
                           labels_ready=ready, current_labels=current_labels,
                           dialog=fragment_requested()), status


@archives_bp.post("/<int:archive_id>/archive")
@archive_access
def archive_folder(archive_id):
    owned_archive(archive_id)
    ArchiveService.set_archived(g.user.user_id, archive_id, True)
    flash("Archive moved to Archived folders.", "success")
    return redirect(url_for("archives.index"))


@archives_bp.post("/<int:archive_id>/restore")
@archive_access
def restore(archive_id):
    owned_archive(archive_id)
    ArchiveService.set_archived(g.user.user_id, archive_id, False)
    flash("Archive restored.", "success")
    return redirect(url_for("archives.detail", archive_id=archive_id))
