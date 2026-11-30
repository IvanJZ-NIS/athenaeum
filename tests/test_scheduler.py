from datetime import datetime, timedelta, timezone

from app.services.scheduling.base import (
    ScheduleState,
    ReviewRating
)

from app.services.scheduling.interval_scheduler import (
    IntervalScheduler
)


NOW = datetime(
    2026, 11, 30, 12, 0,
    tzinfo=timezone.utc
)


def new_card():

    return ScheduleState(
        learning_state="New",
        due_at=NOW
    )


def test_again():

    scheduler = IntervalScheduler()

    result = scheduler.schedule(
        new_card(),
        ReviewRating.AGAIN,
        NOW
    )

    assert result.interval_days == 0

    assert result.learning_state == "Learning"

    assert result.due_at == (
        NOW + timedelta(minutes=10)
    )


def test_good():

    result = IntervalScheduler().schedule(
        new_card(),
        ReviewRating.GOOD,
        NOW
    )

    assert result.interval_days == 3
    assert result.repetitions == 1
    assert result.learning_state == "Review"


def test_easy():

    result = IntervalScheduler().schedule(
        new_card(),
        ReviewRating.EASY,
        NOW
    )

    assert result.interval_days == 7


def test_review_lapse():

    state = ScheduleState(
        learning_state="Review",
        due_at=NOW,
        interval_days=14,
        repetitions=4
    )

    result = IntervalScheduler().schedule(
        state,
        ReviewRating.AGAIN,
        NOW
    )

    assert result.lapse_count == 1
    assert result.repetitions == 0
    assert result.learning_state == "Relearning"
    assert result.due_at == NOW + timedelta(minutes=10)


def test_hard_and_bounded_deterministic_intervals():
    scheduler = IntervalScheduler()
    state = ScheduleState("Review", NOW, interval_days=12, ease_factor=1.35, repetitions=3)
    hard = scheduler.schedule(state, ReviewRating.HARD, NOW)
    assert hard == scheduler.schedule(state, ReviewRating.HARD, NOW)
    assert (hard.interval_days, hard.ease_factor, hard.repetitions, hard.last_reviewed_at) == (14, 1.3, 4, NOW)
    assert hard.interval_days < scheduler.schedule(state, ReviewRating.GOOD, NOW).interval_days
    capped = scheduler.schedule(ScheduleState("Review", NOW, 365, 2.95), ReviewRating.EASY, NOW)
    assert (capped.interval_days, capped.ease_factor) == (365, 3.0)
    lapse = scheduler.schedule(state, ReviewRating.AGAIN, NOW)
    assert scheduler.schedule(lapse, ReviewRating.AGAIN, lapse.due_at).lapse_count == 1
