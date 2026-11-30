import json

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.study_repository import utc_now
from app.routes.archive_access import owned_archive
from app.routes.study_access import form_candidate, owned_deck, require_active, require_confirmation, study_access
from app.services.flashcard_service import FlashcardService


flashcards_bp = Blueprint("flashcards", __name__, url_prefix="/flashcards")


@flashcards_bp.route("/archives/<int:archive_id>/create", methods=["GET", "POST"])
@flashcards_bp.route("/<int:deck_id>/edit", methods=["GET", "POST"])
@study_access
def edit_deck(archive_id=None, deck_id=None):
    deck = owned_deck(deck_id) if deck_id is not None else {}
    archive = owned_archive(deck.get("archive_id", archive_id))
    require_active(archive)
    status = 200
    draft = deck
    if request.method == "POST":
        draft = {key: request.form.get(key, "") for key in ("name", "description")}
        try:
            saved = FlashcardService.save_deck(g.user.user_id, archive.archive_id, **draft, deck_id=deck_id)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Deck saved.", "success")
            return redirect(url_for("flashcards.deck", deck_id=saved))
    return render_template("study/metadata_form.html", archive=archive, draft=draft, label="Deck",
                           editing=deck_id is not None, name_field="name"), status


@flashcards_bp.get("/<int:deck_id>")
@study_access
def deck(deck_id):
    deck = owned_deck(deck_id)
    archive = owned_archive(deck["archive_id"])
    records = Cards.cards(g.user.user_id, deck_id)
    for card in records:
        card["source_snapshot"] = json.loads(card["source_snapshot"]) if card["source_snapshot"] else None
    return render_template("study/deck.html", archive=archive, deck=deck, cards=records,
                           counts=Cards.counts(g.user.user_id, utc_now(), deck_id=deck_id))


@flashcards_bp.post("/<int:deck_id>/delete")
@study_access
def delete_deck(deck_id):
    deck = owned_deck(deck_id)
    require_confirmation()
    try:
        FlashcardService.delete(g.user.user_id, deck)
    except ValueError as error:
        abort(409, description=str(error))
    return redirect(url_for("archives.detail", archive_id=deck["archive_id"], section="flashcards"))


@flashcards_bp.route("/<int:deck_id>/cards/create", methods=["GET", "POST"])
@flashcards_bp.route("/<int:deck_id>/cards/<int:card_id>/edit", methods=["GET", "POST"])
@study_access
def edit_card(deck_id, card_id=None):
    deck = owned_deck(deck_id)
    archive = owned_archive(deck["archive_id"])
    require_active(archive)
    user_id = g.user.user_id
    card = Cards.card(user_id, deck_id, card_id) if card_id is not None else {}
    if card is None:
        abort(404)
    status = 200
    if request.method == "POST":
        card = form_candidate(request.form)
        try:
            FlashcardService.save_card(user_id, deck, card, card_id, reset=request.form.get("reset") == "yes")
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Flashcard saved.", "success")
            return redirect(url_for("flashcards.deck", deck_id=deck_id))
    return render_template("study/item_form.html", archive=archive, card=card, quiz=False,
                           editing=card_id is not None, parent=deck["name"]), status


@flashcards_bp.post("/<int:deck_id>/cards/<int:card_id>/delete")
@study_access
def delete_card(deck_id, card_id):
    deck = owned_deck(deck_id)
    if Cards.card(g.user.user_id, deck_id, card_id) is None:
        abort(404)
    require_confirmation()
    try:
        FlashcardService.delete(g.user.user_id, deck, card_id)
    except ValueError as error:
        abort(409, description=str(error))
    return redirect(url_for("flashcards.deck", deck_id=deck_id))
