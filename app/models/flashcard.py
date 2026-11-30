from app.services.scheduling.base import ScheduleState


def card_schedule(card):
    """Translate a stored card into the scheduler's database-independent state."""
    return ScheduleState(
        learning_state=card["learning_state"], due_at=card["due_at"],
        interval_days=card["interval_days"], ease_factor=float(card["ease_factor"]),
        repetitions=card["repetitions"], lapse_count=card["lapse_count"],
        last_reviewed_at=card["last_reviewed_at"],
    )
