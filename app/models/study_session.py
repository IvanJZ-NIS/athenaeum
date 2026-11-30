from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class SessionStatus(str, Enum):
    RUNNING = "Running"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


@dataclass(frozen=True)
class StudySegment:
    started_at: datetime
    ended_at: datetime

    def seconds_between(self, start, end):
        """Clip at UTC boundaries and round relative to the original segment."""
        first, last = max(self.started_at, start), min(self.ended_at, end)
        if last <= first:
            return 0
        return int((last - self.started_at).total_seconds()) - int((first - self.started_at).total_seconds())


def clock_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
