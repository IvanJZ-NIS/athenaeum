from dataclasses import asdict
import json
from datetime import timedelta

from app.models.flashcard_deck import CardCounts
from app.repositories.study_repository import has_column, select, write


class FlashcardRepository:
    CARDS = """
        FROM flashcards c JOIN flashcard_decks d USING (user_id, deck_id)
        JOIN archives a USING (user_id, archive_id)
        WHERE c.user_id=%s
    """
    DECKS = """
        SELECT d.*, a.name AS archive_name, a.color, a.is_archived,
            (SELECT COUNT(*) FROM flashcards c WHERE c.user_id=d.user_id AND c.deck_id=d.deck_id) AS card_count
        FROM flashcard_decks d JOIN archives a USING (user_id, archive_id)
        WHERE d.user_id=%s
    """

    @staticmethod
    def deck(user_id, deck_id, *, lock=False):
        suffix = " FOR UPDATE" if lock else ""
        return select(FlashcardRepository.DECKS + " AND d.deck_id=%s" + suffix, (user_id, deck_id), one=True)

    @staticmethod
    def decks(user_id, archive_id=None):
        scope = " AND d.archive_id=%s" if archive_id is not None else " AND a.is_archived=FALSE"
        params = (user_id, archive_id) if archive_id is not None else (user_id,)
        return select(FlashcardRepository.DECKS + scope + " ORDER BY a.name, d.name, d.deck_id", params)

    @staticmethod
    def cards(user_id, deck_id):
        return select("SELECT * FROM flashcards WHERE user_id=%s AND deck_id=%s ORDER BY card_id",
                      (user_id, deck_id))

    @staticmethod
    def card(user_id, deck_id, card_id, *, lock=False):
        return select("""
            SELECT * FROM flashcards WHERE user_id=%s AND deck_id=%s AND card_id=%s
        """ + (" FOR UPDATE" if lock else ""), (user_id, deck_id, card_id), one=True)

    @staticmethod
    def _scope(user_id, archive_id, deck_id):
        sql = FlashcardRepository.CARDS + " AND a.is_archived=FALSE"
        params = [user_id]
        if archive_id is not None:
            sql += " AND a.archive_id=%s"
            params.append(archive_id)
        if deck_id is not None:
            sql += " AND d.deck_id=%s"
            params.append(deck_id)
        return sql, params

    @staticmethod
    def counts(user_id, now, *, archive_id=None, deck_id=None):
        if deck_id is None:
            scope, params = FlashcardRepository._scope(user_id, archive_id, None)
        else:
            scope = FlashcardRepository.CARDS + " AND d.deck_id=%s"
            params = [user_id, deck_id]
        scheduled = "c.is_scheduled=TRUE" if has_column("flashcards", "is_scheduled") else "TRUE"
        tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        row = select(f"""
            SELECT COUNT(*) AS total, SUM({scheduled} AND c.learning_state='New') AS new,
                   SUM({scheduled} AND c.learning_state IN ('Learning','Relearning')) AS learning,
                   SUM({scheduled} AND c.learning_state<>'New' AND c.due_at<=%s) AS due,
                   SUM({scheduled} AND c.learning_state<>'New' AND c.due_at<%s) AS due_today
        """ + scope, [now, tomorrow, *params], one=True)
        return CardCounts.from_row(row)

    @staticmethod
    def eligible(user_id, cutoff, new_limit, *, archive_id=None, deck_id=None, session_key=None,
                 deck_ids=None, shuffle=False):
        """Pick oldest due cards first, breaking ties by primary key."""
        sql, params = FlashcardRepository._scope(user_id, archive_id, deck_id)
        sql += FlashcardRepository._participating(deck_ids, params)
        sql += """
            AND c.due_at<=%s
            AND (c.learning_state<>'New' OR %s>0)
            AND NOT EXISTS (
                SELECT 1 FROM flashcard_review_logs h
                WHERE h.user_id=c.user_id AND h.session_key=%s AND h.card_id=c.card_id
            )
        """
        order = "SHA2(CONCAT(%s, ':', c.card_id), 256)" if shuffle else "c.due_at"
        values = [*params, cutoff, new_limit, session_key]
        if shuffle:
            values.append(session_key)
        return select("SELECT c.*, a.archive_id, a.name AS archive_name, a.color, d.name AS deck_name"
                      + sql + f" ORDER BY (c.learning_state='New'), {order}, c.card_id LIMIT 1", values, one=True)

    @staticmethod
    def _participating(deck_ids, params):
        clause = " AND c.is_scheduled=TRUE" if has_column("flashcards", "is_scheduled") else ""
        if deck_ids:
            params.extend(deck_ids)
            clause += " AND c.deck_id IN (" + ",".join(["%s"] * len(deck_ids)) + ")"
        return clause

    @staticmethod
    def queue_size(user_id, cutoff, *, archive_id=None, deck_id=None, deck_ids=None):
        sql, params = FlashcardRepository._scope(user_id, archive_id, deck_id)
        sql += FlashcardRepository._participating(deck_ids, params)
        return select("""
            SELECT COALESCE(SUM(c.learning_state='New'), 0) AS new,
                   COALESCE(SUM(c.learning_state<>'New'), 0) AS due
        """ + sql + " AND c.due_at<=%s", [*params, cutoff], one=True)

    @staticmethod
    def session_progress(user_id, session_key):
        return select("""
            SELECT COUNT(*) AS reviewed,
                   COALESCE(SUM(JSON_UNQUOTE(JSON_EXTRACT(previous_state, '$.learning_state'))='New'), 0) AS new
            FROM flashcard_review_logs WHERE user_id=%s AND session_key=%s
        """, (user_id, session_key), one=True)

    @staticmethod
    def recent(user_id, limit=5):
        return select("""
            SELECT h.rating, h.reviewed_at, c.question, d.deck_id, a.name AS archive_name
            FROM flashcard_review_logs h JOIN flashcards c USING (user_id, card_id)
            JOIN flashcard_decks d USING (user_id, deck_id) JOIN archives a USING (user_id, archive_id)
            WHERE h.user_id=%s AND a.is_archived=FALSE ORDER BY h.reviewed_at DESC, h.review_id DESC LIMIT %s
        """, (user_id, limit))

    @staticmethod
    def upcoming(user_id, now, limit=5):
        scheduled = FlashcardRepository._participating(None, [])
        return select("SELECT c.question, c.due_at, d.deck_id, a.name AS archive_name"
                      + FlashcardRepository.CARDS + scheduled + """
            AND a.is_archived=FALSE AND c.learning_state<>'New' AND c.due_at>%s
            ORDER BY c.due_at, c.card_id LIMIT %s
        """, (user_id, now, limit))

    @staticmethod
    def reviewed_today(user_id, now):
        return select("""
            SELECT COUNT(DISTINCT h.card_id) AS total
            FROM flashcard_review_logs h JOIN flashcards c USING (user_id, card_id)
            JOIN flashcard_decks d USING (user_id, deck_id) JOIN archives a USING (user_id, archive_id)
            WHERE h.user_id=%s AND a.is_archived=FALSE AND h.reviewed_at BETWEEN %s AND %s
        """, (user_id, now.replace(hour=0, minute=0, second=0, microsecond=0), now), one=True)["total"]

    @staticmethod
    def add_card(user_id, deck_id, candidate, now, source=None):
        field, value = (", is_scheduled", ", FALSE") if has_column("flashcards", "is_scheduled") else ("", "")
        return write(f"""
            INSERT INTO flashcards (user_id, deck_id, question, answer, explanation, due_at, source_snapshot{field})
            VALUES (%s, %s, %s, %s, %s, %s, %s{value})
        """, (user_id, deck_id, candidate["question"], candidate["answer"], candidate["explanation"],
              now, json.dumps(source) if source else None))

    @staticmethod
    def practice_cards(user_id, archive_id, deck_ids):
        sql, params = FlashcardRepository._scope(user_id, archive_id, None)
        sql += " AND c.deck_id IN (" + ",".join(["%s"] * len(deck_ids)) + ")"
        schedule = "c.is_scheduled" if has_column("flashcards", "is_scheduled") else "TRUE AS is_scheduled"
        return select(f"SELECT c.card_id,c.deck_id,c.question,{schedule}" + sql + " ORDER BY c.card_id LIMIT 251",
                      [*params, *deck_ids])

    @staticmethod
    def enroll(user_id, card_ids):
        placeholders = ",".join(["%s"] * len(card_ids))
        write(f"""
            UPDATE flashcards c JOIN flashcard_decks d USING (user_id, deck_id)
            JOIN archives a USING (user_id, archive_id) SET c.is_scheduled=TRUE
            WHERE c.user_id=%s AND a.is_archived=FALSE AND c.is_scheduled=FALSE
            AND c.card_id IN ({placeholders})
        """, (user_id, *card_ids))

    @staticmethod
    def save_deck(user_id, archive_id, name, description, deck_id):
        if deck_id is None:
            return write("""
                INSERT INTO flashcard_decks (user_id, archive_id, name, description) VALUES (%s,%s,%s,%s)
            """, (user_id, archive_id, name, description))
        write("""
            UPDATE flashcard_decks SET name=%s, description=%s WHERE user_id=%s AND archive_id=%s AND deck_id=%s
        """, (name, description, user_id, archive_id, deck_id))
        return deck_id

    @staticmethod
    def update_card(user_id, deck_id, card_id, candidate, reset_at):
        schedule = ""
        params = [candidate["question"], candidate["answer"], candidate["explanation"]]
        if reset_at is not None:
            schedule = """, learning_state='New', due_at=%s, interval_days=0, ease_factor=2.5,
                          repetitions=0, lapse_count=0, last_reviewed_at=NULL"""
            params.append(reset_at)
        write("UPDATE flashcards SET question=%s, answer=%s, explanation=%s, revision=revision+1"
              + schedule + " WHERE user_id=%s AND deck_id=%s AND card_id=%s",
              [*params, user_id, deck_id, card_id])

    @staticmethod
    def delete(user_id, deck_id, card_id):
        if card_id is None:
            write("DELETE FROM flashcard_decks WHERE user_id=%s AND deck_id=%s", (user_id, deck_id))
        else:
            write("DELETE FROM flashcards WHERE user_id=%s AND deck_id=%s AND card_id=%s",
                  (user_id, deck_id, card_id))

    @staticmethod
    def save_review(user_id, card_id, rating, state, updated, now, session_key):
        write("""
            UPDATE flashcards SET learning_state=%s, due_at=%s, interval_days=%s, ease_factor=%s,
                repetitions=%s, lapse_count=%s, last_reviewed_at=%s, revision=revision+1
            WHERE user_id=%s AND card_id=%s
        """, (updated.learning_state, updated.due_at, updated.interval_days, updated.ease_factor,
              updated.repetitions, updated.lapse_count, now, user_id, card_id))
        write("""
            INSERT INTO flashcard_review_logs
                (user_id, card_id, rating, previous_state, updated_state, reviewed_at, session_key)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (user_id, card_id, rating, json.dumps(asdict(state), default=str),
              json.dumps(asdict(updated), default=str), now, session_key))

    @staticmethod
    def has_draft(user_id, deck_id, draft_id):
        return bool(select("""
            SELECT 1 FROM flashcards WHERE user_id=%s AND deck_id=%s
            AND JSON_UNQUOTE(JSON_EXTRACT(source_snapshot, '$.draft_id'))=%s LIMIT 1
        """, (user_id, deck_id, draft_id), one=True))
