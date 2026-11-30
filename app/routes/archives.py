from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import study_ready, utc_now
from app.repositories.material_repository import MaterialRepository
from app.repositories.note_repository import NoteRepository
from app.repositories.subject_repository import SubjectRepository
from app.repositories.summary_repository import SummaryRepository
from app.routes.archive_access import archive_access, owned_archive
from app.services.archive_service import ArchiveService


archives_bp = Blueprint("archives", __name__, url_prefix="/archives")
SECTIONS = {
    "overview": "Overview", "documents": "Documents & Modules", "notes": "Notes & Folios",
    "summaries": "Summaries", "flashcards": "Flashcards", "quizzes": "Quizzes",
}


@archives_bp.get("/")
@archive_access
def index():
    archived = request.args.get("view") == "archived"
    search = request.args.get("q", "").strip()
    if len(search) > 150:
        abort(400)
    folders = ArchiveRepository.find_all(g.user.user_id, archived=archived, search=search, include_study=study_ready())
    return render_template("archives/index.html", archives=folders, archived=archived, search=search)


@archives_bp.get("/<int:archive_id>", defaults={"section": "overview"})
@archives_bp.get("/<int:archive_id>/<section>")
@archive_access
def detail(archive_id, section):
    if section not in SECTIONS:
        abort(404)
    archive = owned_archive(archive_id)
    user_id = g.user.user_id
    context = {"recall_ready": study_ready()}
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
    elif section == "notes":
        search = request.args.get("q", "").strip()
        if len(search) > 150:
            abort(400)
        context.update(search=search, notes=NoteRepository.find_all(user_id, archive_id, search))
    elif section == "summaries":
        context["summaries"] = SummaryRepository.find_all(user_id, archive_id)
    return render_template("archives/detail.html", archive=archive, sections=SECTIONS, section=section, **context)


@archives_bp.route("/create", methods=["GET", "POST"])
@archives_bp.route("/<int:archive_id>/edit", methods=["GET", "POST"])
@archive_access
def edit(archive_id=None):
    archive = owned_archive(archive_id) if archive_id is not None else None
    user_id = g.user.user_id
    status = 200
    if request.method == "POST":
        try:
            archive_id = ArchiveService.save(
                user_id, name=request.form.get("name", ""), description=request.form.get("description", ""),
                color=request.form.get("custom_color", "").strip() or request.form.get("color", ""),
                subject_id=request.form.get("subject_id", ""), archive=archive,
            )
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Archive saved.", "success")
            return redirect(url_for("archives.detail", archive_id=archive_id))
    subjects = [
        subject for subject in SubjectRepository.find_all(user_id, include_archived=True)
        if not subject.is_archived or (archive and archive.subject_id == subject.subject_id)
    ]
    return render_template("archives/form.html", archive=archive, presets=ArchiveService.COLORS, subjects=subjects), status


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
