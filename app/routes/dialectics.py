from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import utc_now
from app.routes.archive_access import owned_archive
from app.routes.study_access import owned_deck, require_active, study_access
from app.services.flashcard_service import FlashcardService as Reviews
from app.services.study_tokens import read
from app.utils.decorators import learner_required


dialectics_bp = Blueprint("dialectics", __name__, url_prefix="/dialectics")


@dialectics_bp.get("/")
@learner_required
def index():
    return redirect(url_for("archives.index", _anchor="daily-recollection"))


def recollection_context(user_id):
    now = utc_now()
    return dict(counts=Cards.counts(user_id, now), decks=Cards.decks(user_id),
                recent_reviews=Cards.recent(user_id), upcoming=Cards.upcoming(user_id, now),
                quizzes=[quiz for quiz in Quizzes.quizzes(user_id) if quiz["question_count"]],
                attempts=Quizzes.attempts(user_id, limit=5))


@dialectics_bp.post("/review/start")
@dialectics_bp.post("/review/start/archive/<int:archive_id>")
@dialectics_bp.post("/review/start/deck/<int:deck_id>")
@study_access
def start(archive_id=None, deck_id=None):
    if deck_id is not None:
        archive_id = owned_deck(deck_id)["archive_id"]
    if archive_id is not None:
        require_active(owned_archive(archive_id))
    token = Reviews.start(g.user.user_id, archive_id, deck_id)
    return redirect(url_for("dialectics.review", session=token))


@dialectics_bp.route("/review", methods=["GET", "POST"])
@study_access
def review():
    user_id = g.user.user_id
    token = request.args.get("session", "")
    try:
        session = read("study-session", token, user_id)
    except ValueError as error:
        abort(400, description=str(error))
    if request.method == "POST":
        try:
            saved = Reviews.review(user_id, session, request.form.get("card_token", ""), request.form.get("rating", ""))
            if not saved:
                flash("That card changed. The current review queue is shown.")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("dialectics.review", session=token))
    card, reviewed = Reviews.next_card(user_id, session)
    previews, card_token = Reviews.preview(user_id, session, card) if card else ({}, "")
    return render_template("study/review.html", card=card, previews=previews, card_token=card_token,
                           reviewed=reviewed, total=max(reviewed + bool(card), session["total"]),
                           review_archive_id=session.get("archive_id"))
