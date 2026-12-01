from dataclasses import dataclass, field
from datetime import date, timedelta

from app.models.study_session import StudySegment
from app.repositories.classification_repository import ClassificationRepository, classifications_ready
from app.repositories.study_repositories import StudySessionRepository as Sessions
from app.services.planner_time import day_bounds, local_time, utc_midnight


@dataclass
class DailyStudy:
    date: date
    active_seconds: int = 0
    completed_count: int = 0
    subjects: dict = field(default_factory=dict)
    archives: dict = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    sessions: dict = field(default_factory=dict)


class StudyAnalyticsService:
    @staticmethod
    def daily(user_id, first, last, zone, *, archive_id=None, label_id=None):
        """Return inclusive local-date records suitable for a calendar or heatmap."""
        days = (last - first).days + 1
        if not 1 <= days <= 366:
            raise ValueError("Choose a range of up to 366 days.")
        start, end = utc_midnight(first, zone), utc_midnight(last + timedelta(days=1), zone)
        sessions = Sessions.completed_between(user_id, start, end, archive_id=archive_id)
        segments = Sessions.closed_segments_between(user_id, start, end, archive_id=archive_id)
        if classifications_ready():
            labels = ClassificationRepository.labels_for_sessions(user_id, [row["session_id"] for row in sessions])
            for row in sessions:
                row["labels"] = labels.get(row["session_id"], [])
        if label_id is not None:
            sessions = [
                row for row in sessions
                if any(label["subject_id"] == label_id for label in row.get("labels", ()))
                or (not row.get("classifications_recorded") and row["subject_id"] == label_id)
            ]
            ids = {row["session_id"] for row in sessions}
            segments = [row for row in segments if row["session_id"] in ids]
        return StudyAnalyticsService.allocate(first, last, zone, sessions, segments)

    @staticmethod
    def allocate(first, last, zone, sessions, segments):
        dates = (first + timedelta(days=i) for i in range((last - first).days + 1))
        result = {day: DailyStudy(day) for day in dates}
        lookup = {row["session_id"]: row for row in sessions}
        for row in sessions:
            day = local_time(row["ended_at"], zone).date()
            if day in result:
                result[day].completed_count += 1
                result[day].sessions[row["session_id"]] = row | {"seconds_today": 0}

        for row in segments:
            session_id = row["session_id"]
            session = lookup.get(session_id)
            if session is None or row["ended_at"] <= row["started_at"]:
                continue
            segment = StudySegment(row["started_at"], row["ended_at"])
            day = max(first, local_time(segment.started_at, zone).date())
            end_day = min(last, local_time(segment.ended_at, zone).date())
            while day <= end_day:
                seconds = segment.seconds_between(*day_bounds(day, zone))
                if seconds:
                    record = result[day]
                    record.active_seconds += seconds
                    for group, key, label in ((record.subjects, "subject_id", "subject_name"),
                                              (record.archives, "archive_id", "archive_name")):
                        bucket = group.setdefault(session[key], {"name": session[label], "seconds": 0})
                        bucket["seconds"] += seconds
                    for label in session.get("labels", ()):
                        bucket = record.labels.setdefault(label["subject_id"], {"name": label["name"], "seconds": 0})
                        bucket["seconds"] += seconds
                    activity = record.sessions.setdefault(session_id, session | {"seconds_today": 0})
                    activity["seconds_today"] += seconds
                day += timedelta(days=1)
        return result

    @staticmethod
    def summarize(days):
        """Aggregate an existing daily series without issuing additional queries."""
        summary = {"active_seconds": 0, "completed_count": 0, "subjects": {}, "archives": {}, "labels": {}}
        for day in days.values():
            summary["active_seconds"] += day.active_seconds
            summary["completed_count"] += day.completed_count
            for group in ("subjects", "archives", "labels"):
                for key, item in getattr(day, group).items():
                    row = summary[group].setdefault(key, {"name": item["name"], "seconds": 0})
                    row["seconds"] += item["seconds"]
        return summary
