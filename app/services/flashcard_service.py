from datetime import datetime
from uuid import uuid4

from flask import current_app

from app.models.flashcard import card_schedule
from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.study_repository import utc_now
from app.services.archive_service import ArchiveService
from app.services.generation.contracts import validate_candidates, validate_study_metadata
from app.services.scheduling.base import ReviewRating
from app.services.scheduling.interval_scheduler import IntervalScheduler
from app.services.study_tokens import issue, read


class FlashcardService:
    @staticmethod
    def save_deck(user_id, archive_id, name, description, deck_id=None):
        name, description = validate_study_metadata(name, description)
        with ArchiveService.atomic_edit(user_id, archive_id):
            return Cards.save_deck(user_id, archive_id, name, description, deck_id)

    @staticmethod
    def save_card(user_id, deck, candidate, card_id=None, *, reset=False):
        candidate, = validate_candidates([candidate], 1)
        now = utc_now()
        with ArchiveService.atomic_edit(user_id, deck["archive_id"]):
            if not Cards.deck(user_id, deck["deck_id"], lock=True):
                raise ValueError("This deck no longer exists.")
            if card_id is None:
                return Cards.add_card(user_id, deck["deck_id"], candidate, now)
            if not Cards.card(user_id, deck["deck_id"], card_id, lock=True):
                raise ValueError("This flashcard no longer exists.")
            Cards.update_card(user_id, deck["deck_id"], card_id, candidate, now if reset else None)
            return card_id

    @staticmethod
    def delete(user_id, deck, card_id=None):
        with ArchiveService.atomic_edit(user_id, deck["archive_id"]):
            Cards.delete(user_id, deck["deck_id"], card_id)

    @staticmethod
    def _scheduler():
        return current_app.config["STUDY_SCHEDULER"]

    @staticmethod
    def start(user_id, archive_id=None, deck_id=None, *, deck_ids=None, shuffle=False):
        cutoff = utc_now()
        config_limit = current_app.config["STUDY_NEW_CARD_LIMIT"]
        size = Cards.queue_size(user_id, cutoff, archive_id=archive_id, deck_id=deck_id, deck_ids=deck_ids)
        return issue("study-session", {
            "user_id": user_id, "id": uuid4().hex, "cutoff": cutoff.isoformat(),
            "archive_id": archive_id, "deck_id": deck_id, "new_limit": config_limit,
            "deck_ids": deck_ids, "shuffle": shuffle,
            "total": int(size["due"]) + min(config_limit, int(size["new"])),
        })

    @classmethod
    def next_card(cls, user_id, session):
        progress = Cards.session_progress(user_id, session["id"])
        card = Cards.eligible(
            user_id, datetime.fromisoformat(session["cutoff"]), session["new_limit"] - int(progress["new"]),
            archive_id=session["archive_id"], deck_id=session["deck_id"], session_key=session["id"],
            deck_ids=session.get("deck_ids"), shuffle=session.get("shuffle", False),
        )
        return card, progress["reviewed"]

    @classmethod
    def preview(cls, user_id, session, card):
        now = utc_now()
        state = card_schedule(card)
        previews = {}
        for rating in ReviewRating:
            next_state = cls._scheduler().schedule(state, rating, now)
            previews[rating.value] = (f"{next_state.interval_days} days" if next_state.interval_days > 1 else
                                     "1 day" if next_state.interval_days == 1 else
                                     f"{int((next_state.due_at - now).total_seconds() / 60)} min")
        token = issue("study-card", {
            "user_id": user_id, "session_id": session["id"], "archive_id": card["archive_id"],
            "deck_id": card["deck_id"], "card_id": card["card_id"], "revision": card["revision"],
        })
        return previews, token

    @classmethod
    def review(cls, user_id, session, token, rating):
        item = read("study-card", token, user_id)
        if item["session_id"] != session["id"]:
            raise ValueError("Open a fresh review card.")
        rating = ReviewRating(rating)
        with ArchiveService.atomic_edit(user_id, item["archive_id"]):
            card = Cards.card(user_id, item["deck_id"], item["card_id"], lock=True)
            if card is None or card["revision"] != item["revision"]:
                return False
            eligible, _ = cls.next_card(user_id, session)
            if eligible is None or eligible["card_id"] != card["card_id"]:
                raise ValueError("The review queue changed. Open the current card.")
            state = card_schedule(card)
            now = utc_now()
            updated = cls._scheduler().schedule(state, rating, now)
            Cards.save_review(user_id, card["card_id"], rating.value, state, updated, now, session["id"])
            return True
