from datetime import timedelta

from app.repositories.calendar_repository import CalendarRepository
from app.repositories.classification_repository import classifications_ready, planner_links_ready
from app.services.planner_time import local_time, utc_midnight


class ReminderService:
    @staticmethod
    def agenda(user_id, now, zone, filters=None):
        scope = {}
        if filters:
            if filters.entry_type in ("study", "task"):
                return {"overdue": [], "due": [], "upcoming": []}
            scope = {"archive_id": filters.archive_id, "label_id": filters.label_id,
                     "event_type": None if filters.entry_type in ("", "event") else filters.entry_type,
                     "archive_labels": classifications_ready() and planner_links_ready()}
        today = local_time(now, zone).date()
        midnight = utc_midnight(today, zone)
        next_second = now + timedelta(seconds=1)
        return {
            "overdue": CalendarRepository.reminders(user_id, None, midnight, newest_first=True, **scope),
            "due": CalendarRepository.reminders(user_id, midnight, next_second, **scope),
            "upcoming": CalendarRepository.reminders(user_id, next_second, None, **scope),
        }
