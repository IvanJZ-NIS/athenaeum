from dataclasses import replace
from datetime import datetime, timedelta

from app.services.scheduling.base import ReviewRating, ScheduleState, Scheduler


class IntervalScheduler(Scheduler):
    """A deterministic interval policy with configurable MVP defaults."""

    def __init__(self, *, again_minutes=10, good_days=3, easy_days=7,
                 min_ease=1.3, max_ease=3.0, max_interval=365):
        if again_minutes < 1 or not 1 <= good_days <= easy_days <= max_interval:
            raise ValueError("Invalid study interval settings.")
        if not 1 <= min_ease <= 2.5 <= max_ease:
            raise ValueError("Study ease bounds must include the starting ease of 2.5.")
        self.again_minutes = again_minutes
        self.good_days = good_days
        self.easy_days = easy_days
        self.min_ease = min_ease
        self.max_ease = max_ease
        self.max_interval = max_interval

    def schedule(self, state: ScheduleState, rating: ReviewRating, now: datetime) -> ScheduleState:
        if not isinstance(rating, ReviewRating):
            raise ValueError("Invalid review rating.")
        ease = min(self.max_ease, max(self.min_ease, state.ease_factor))
        if rating is ReviewRating.AGAIN:
            return replace(
                state,
                learning_state="Relearning" if state.learning_state in ("Review", "Relearning") else "Learning",
                due_at=now + timedelta(minutes=self.again_minutes),
                interval_days=0,
                ease_factor=round(max(self.min_ease, ease - 0.2), 2),
                repetitions=0,
                lapse_count=state.lapse_count + int(state.learning_state == "Review"),
                last_reviewed_at=now,
            )

        previous = state.interval_days
        if rating is ReviewRating.HARD:
            interval = max(1, round(previous * 1.2))
            ease = max(self.min_ease, ease - 0.15)
        elif rating is ReviewRating.GOOD:
            interval = max(previous + 1, round(previous * ease)) if previous else self.good_days
        else:
            interval = max(previous + 1, round(previous * ease * 1.3)) if previous else self.easy_days
            ease = min(self.max_ease, ease + 0.15)

        interval = min(interval, self.max_interval)
        return replace(
            state, learning_state="Review", due_at=now + timedelta(days=interval),
            interval_days=interval, ease_factor=round(ease, 2),
            repetitions=state.repetitions + 1, last_reviewed_at=now,
        )
