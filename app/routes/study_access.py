from functools import wraps

from flask import abort, g, make_response, render_template, request

from app.repositories.flashcard_repository import FlashcardRepository
from app.repositories.quiz_repository import QuizRepository
from app.repositories.study_repository import study_ready
from app.routes.archive_access import archive_access


def study_access(view):
    @archive_access
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not study_ready():
            return render_template("study/setup.html"), 503
        response = make_response(view(*args, **kwargs))
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    return wrapped


def owned_deck(deck_id):
    deck = FlashcardRepository.deck(g.user.user_id, deck_id)
    if deck is None:
        abort(404)
    return deck


def owned_quiz(quiz_id):
    quiz = QuizRepository.quiz(g.user.user_id, quiz_id)
    if quiz is None:
        abort(404)
    return quiz


def require_active(archive):
    if archive.is_archived:
        abort(409, description="Restore this archive to change or review its study content.")


def require_confirmation():
    if request.form.get("confirm") != "yes":
        abort(400, description="Confirm the deletion first.")


def form_candidate(form, prefix="", *, quiz=False):
    candidate = {field: form.get(prefix + field, "") for field in ("question", "explanation")}
    if quiz:
        candidate["choices"] = form.get(prefix + "choices", "").splitlines()
        candidate["correct_choice_index"] = form.get(prefix + "correct_choice_index", type=int)
    else:
        candidate["answer"] = form.get(prefix + "answer", "")
    return candidate
