from datetime import timedelta

from app.services.study_analytics_service import StudyAnalyticsService


PERIODS = {"30": "30 days", "90": "90 days", "180": "180 days", "year": "12 months"}


def period_start(today, period):
    if period != "year":
        return today - timedelta(days=int(period) - 1)
    prior = today.replace(year=today.year - 1, day=28 if today.month == 2 and today.day == 29 else today.day)
    return prior + timedelta(days=1)


def intensity(seconds):
    return sum(seconds >= boundary for boundary in (1, 1800, 3600, 7200))


class HeatmapService:
    @staticmethod
    def build(user_id, today, zone, period, selected=None, *, archive_id=None, label_id=None):
        first = period_start(today, period)
        selected = selected if selected and first <= selected <= today else today
        days = StudyAnalyticsService.daily(user_id, first, today, zone, archive_id=archive_id, label_id=label_id)
        first_monday = first - timedelta(days=first.weekday())
        weeks = []
        day = first_monday
        while day <= today:
            dates = [day + timedelta(days=offset) for offset in range(7)]
            cells = [days.get(value) for value in dates]
            boundary = next((value for value in dates if value in days and (value == first or value.day == 1)), None)
            weeks.append({"index": len(weeks), "month": boundary.strftime("%b") if boundary else "", "cells": cells})
            day += timedelta(days=7)
        return {"first": first, "today": today, "selected": days[selected], "weeks": weeks,
                "seconds": sum(item.active_seconds for item in days.values()),
                "active_days": sum(item.active_seconds > 0 for item in days.values()), "period": period}
