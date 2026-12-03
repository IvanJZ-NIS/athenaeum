from random import SystemRandom

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import has_column, utc_now
from app.repositories.study_repositories import learner_transaction
from app.routes.archive_access import owned_archive
from app.routes.entry_dialog import fragment_requested
from app.routes.study_access import owned_deck, require_active, study_access
from app.services.flashcard_service import FlashcardService as Reviews
from app.services.planner_time import optional_id
from app.services.study_tokens import issue, read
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


@dialectics_bp.get("/review/setup")
@study_access
def setup():
    archive_id = request.args.get("archive_id", type=int)
    if archive_id is not None:
        require_active(owned_archive(archive_id))
    return _setup_page(archive_id)


def _setup_page(archive_id, status=200):
    return render_template("study/review_setup.html", decks=Cards.decks(g.user.user_id, archive_id),
                           archive_id=archive_id, dialog=fragment_requested()), status


def _open_session(endpoint, token):
    destination = url_for(endpoint, session=token)
    if fragment_requested():
        return "", 204, {"X-Athenaeum-Location": destination, "Cache-Control": "private, no-store"}
    return redirect(destination)


@dialectics_bp.post("/review/start")
@dialectics_bp.post("/review/start/archive/<int:archive_id>")
@dialectics_bp.post("/review/start/deck/<int:deck_id>")
@study_access
def start(archive_id=None, deck_id=None):
    if deck_id is not None:
        archive_id = owned_deck(deck_id)["archive_id"]
    if archive_id is not None:
        require_active(owned_archive(archive_id))
    user_id = g.user.user_id
    selected, shuffle = None, request.form.get("shuffle") == "yes"
    mode = request.form.get("mode")
    if mode is not None:
        try:
            selected = sorted({optional_id(value) for value in request.form.getlist("deck_ids") if value})
        except ValueError as error:
            abort(400, description=str(error))
        allowed = {item["deck_id"] for item in Cards.decks(user_id, archive_id)}
        if mode not in ("practice", "scheduled") or not selected or len(selected) > 50 or not set(selected) <= allowed:
            flash("Choose between 1 and 50 of your active decks.", "error")
            return _setup_page(archive_id, 400)
        if mode == "practice":
            cards = Cards.practice_cards(user_id, archive_id, selected)
            if not cards or len(cards) > 250:
                flash("Choose decks containing between 1 and 250 cards.", "error")
                return _setup_page(archive_id, 400)
            if shuffle:
                SystemRandom().shuffle(cards)
            token = issue("practice", {"user_id": user_id, "decks": selected, "archive_id": archive_id,
                                      "ids": [card["card_id"] for card in cards]})
            return _open_session("dialectics.practice", token)
    token = Reviews.start(user_id, archive_id, deck_id, deck_ids=selected, shuffle=shuffle)
    return _open_session("dialectics.review", token)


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


@dialectics_bp.route("/practice", methods=["GET", "POST"])
@study_access
def practice():
    user_id = g.user.user_id
    token = request.args.get("session", "")
    try:
        session = read("practice", token, user_id)
    except ValueError as error:
        abort(400, description=str(error))
    available = {item["card_id"]: item
                 for item in Cards.practice_cards(user_id, session["archive_id"], session["decks"])}
    ids = [card_id for card_id in session["ids"] if card_id in available]
    position = min(len(ids), max(0, request.args.get("position", 0, type=int)))
    enabled = has_column("flashcards", "is_scheduled")
    if request.method == "POST":
        if not enabled or position < len(ids):
            abort(409)
        try:
            chosen = {optional_id(value) for value in request.form.getlist("card_ids")}
        except ValueError as error:
            abort(400, description=str(error))
        if not chosen <= set(ids):
            abort(400, description="Select cards from this practice session.")
        if chosen:
            with learner_transaction(user_id):
                Cards.enroll(user_id, sorted(chosen))
            flash("Selected cards added to spaced repetition.", "success")
        return redirect(url_for("archives.index", _anchor="daily-recollection"))
    card = Cards.card(user_id, available[ids[position]]["deck_id"], ids[position]) if position < len(ids) else None
    enrollment = []
    if position == len(ids) and enabled:
        enrollment = [available[card_id] for card_id in ids if not available[card_id]["is_scheduled"]]
    return render_template("study/practice.html", card=card, session=token, position=position, total=len(ids),
                           enrollment=enrollment, archive_id=session["archive_id"])
