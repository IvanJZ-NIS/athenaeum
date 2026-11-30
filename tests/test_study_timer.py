from datetime import datetime, timezone

import pytest

from app.services.study_timer import (
    StudyTimer,
    SessionStatus
)


def test_pause_running_session():

    result = StudyTimer.validate_transition(
        "Running", "Paused"
    )

    assert result == SessionStatus.PAUSED


def test_resume_paused_session():

    result = StudyTimer.validate_transition(
        "Paused", "Running"
    )

    assert result == SessionStatus.RUNNING


def test_completed_session_cannot_resume():

    with pytest.raises(ValueError):

        StudyTimer.validate_transition(
            "Completed", "Running"
        )


def test_study_duration():

    start = datetime(
        2026, 11, 30, 19, 0,
        tzinfo=timezone.utc
    )

    end = datetime(
        2026, 11, 30, 19, 30,
        tzinfo=timezone.utc
    )

    assert StudyTimer.calculate_duration(
        start, end
    ) == 1800


def test_cancel_is_terminal_and_negative_segments_are_rejected():
    from app.services.study_timer import InvalidTransition

    assert StudyTimer.validate_transition("Paused", "Cancelled") == SessionStatus.CANCELLED
    with pytest.raises(InvalidTransition, match="Cancelled"):
        StudyTimer.validate_transition("Cancelled", "Running")
    with pytest.raises(ValueError, match="precede"):
        StudyTimer.calculate_duration(datetime(2026, 11, 30), datetime(2026, 11, 29))
