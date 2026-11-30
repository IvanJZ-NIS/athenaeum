from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class ReviewRating(str, Enum):

    AGAIN = "Again"
    HARD = "Hard"
    GOOD = "Good"
    EASY = "Easy"


@dataclass(frozen=True)
class ScheduleState:

    learning_state: str
    due_at: datetime
    interval_days: int = 0
    ease_factor: float = 2.5
    repetitions: int = 0
    lapse_count: int = 0
    last_reviewed_at: datetime | None = None


class Scheduler(ABC):

    @abstractmethod
    def schedule(
        self,
        state: ScheduleState,
        rating: ReviewRating,
        now: datetime
    ) -> ScheduleState:

        raise NotImplementedError
