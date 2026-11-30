from datetime import timezone

from app.models.study_session import SessionStatus


class InvalidTransition(ValueError):
    """The requested timer operation does not follow the current state."""


class StudyTimer:

    TRANSITIONS = {
        SessionStatus.RUNNING: {
            SessionStatus.PAUSED,
            SessionStatus.COMPLETED,
            SessionStatus.CANCELLED
        },

        SessionStatus.PAUSED: {
            SessionStatus.RUNNING,
            SessionStatus.COMPLETED,
            SessionStatus.CANCELLED
        },

        SessionStatus.COMPLETED: set(),

        SessionStatus.CANCELLED: set()
    }

    @classmethod
    def validate_transition(cls, current, target):

        current = SessionStatus(current)
        target = SessionStatus(target)

        if target not in cls.TRANSITIONS[current]:

            raise InvalidTransition(
                f"Cannot change session from "
                f"{current.value} to {target.value}."
            )

        return target

    @staticmethod
    def calculate_duration(started_at, ended_at):
        if started_at.utcoffset() is not None and ended_at.utcoffset() is not None:
            started_at = started_at.astimezone(timezone.utc)
            ended_at = ended_at.astimezone(timezone.utc)

        if ended_at < started_at:

            raise ValueError(
                "End time cannot precede start time."
            )

        return int(
            (ended_at - started_at).total_seconds()
        )
