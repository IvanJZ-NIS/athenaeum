from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.material_repository import MaterialRepository
from app.repositories.note_repository import NoteRepository
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.summary_repository import SummaryRepository
from app.routes.archive_access import owned_archive
from app.routes.entry_dialog import form_saved, fragment_requested
from app.routes.study_access import form_candidate, owned_deck, owned_quiz, require_active, study_access
from app.services.study_generation_service import StudyGenerationService as Generation
from app.services.study_tokens import read


study_generation_bp = Blueprint("study_generation", __name__, url_prefix="/study-generation")


@study_generation_bp.route("/<int:archive_id>/<mode>", methods=["GET", "POST"])
@study_access
def draft(archive_id, mode):
    if mode not in ("flashcards", "quizzes"):
        abort(404)
    archive = owned_archive(archive_id)
    require_active(archive)
    user_id = g.user.user_id
    quiz = mode == "quizzes"
    candidates, token, pages, locations = [], "", [], []
    target_id = request.form.get("target_id", type=int)
    source = (request.form if request.method == "POST" else request.args).get("source", "")
    count = request.form.get("count", 1, type=int)
    enabled = current_app.config["LOCAL_STUDY_GENERATION_ENABLED"]
    status = 200
    if request.method == "POST":
        try:
            action = request.form.get("action")
            if action == "preview":
                kind, _, identifier = source.partition(":")
                if not identifier.isascii() or not identifier.isdecimal() or len(identifier) > 10:
                    raise ValueError("Select a source.")
                candidates, token = Generation.preview(user_id, archive_id, kind, int(identifier), count, quiz=quiz)
                pages = [item.get("source_reference") for item in candidates]
                locations = read("study-generation", token, user_id).get("locations", [])
            elif action == "approve":
                token = request.form.get("draft_token", "")
                signed = read("study-generation", token, user_id)
                if signed["archive_id"] != archive_id or signed["quiz"] != quiz:
                    raise ValueError("Open the original draft form.")
                pages = signed["pages"]
                locations = signed.get("locations", [])
                candidates = [form_candidate(request.form, f"item{index}_", quiz=quiz) | {
                    "removed": request.form.get(f"item{index}_remove") == "yes"
                } for index in range(len(pages))]
                retained = {index: item for index, item in enumerate(candidates) if not item["removed"]}
                if not enabled:
                    raise ValueError("Local study generation is disabled. Create questions manually.")
                if target_id is None:
                    raise ValueError("Choose a target.")
                target = owned_quiz(target_id) if quiz else owned_deck(target_id)
                Generation.approve(user_id, archive_id, target, token, retained, quiz=quiz)
                flash("Approved questions saved.", "success")
                if fragment_requested():
                    return form_saved()
                return redirect(url_for("quizzes.quiz", quiz_id=target_id) if quiz
                                else url_for("flashcards.deck", deck_id=target_id))
            else:
                raise ValueError("Choose Preview or Save approved questions.")
        except ValueError as error:
            flash(str(error), "error")
            status = 400
    sources = {
        "Documents": [(f"document:{item.material_id}", item.title)
                          for item in MaterialRepository.find_all(user_id, archive_id)],
        "Notes and folios": [(f"note:{item.note_id}", item.title)
                            for item in NoteRepository.find_all(user_id, archive_id)],
        "Saved summaries": [(f"summary:{item['summary_id']}", item["body"]["title"])
                            for item in SummaryRepository.find_all(user_id, archive_id)],
    }
    return render_template("study/generation.html", archive=archive, quiz=quiz, mode=mode, source=source,
                           count=count, max_count=Generation.MAX_COUNT, sources=sources, enabled=enabled,
                           candidates=candidates, token=token, pages=pages, locations=locations, target_id=target_id,
                           targets=Quizzes.quizzes(user_id) if quiz else Cards.decks(user_id),
                           dialog=fragment_requested(), wide_dialog=True), status
