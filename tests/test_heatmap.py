from datetime import date, datetime

from app.services.heatmap_service import HeatmapService, intensity, period_start
from app.services.planner_time import zone_for
from app.services.study_analytics_service import StudyAnalyticsService


def test_heatmap_range_thresholds_and_midnight_allocation(monkeypatch):
    today = date(2026, 12, 1)
    zone = zone_for()
    first = period_start(today, "30")
    session = {"session_id": 4, "ended_at": datetime(2026, 11, 30, 16, 25),
               "subject_id": 1, "subject_name": "Primary", "archive_id": 2, "archive_name": "Reading",
               "labels": [{"subject_id": 1, "name": "Primary"}, {"subject_id": 5, "name": "Secondary"}]}
    segments = [{"session_id": 4, "started_at": datetime(2026, 11, 30, 15, 50),
                 "ended_at": datetime(2026, 11, 30, 16)},
                {"session_id": 4, "started_at": datetime(2026, 11, 30, 16, 10),
                 "ended_at": datetime(2026, 11, 30, 16, 25)},
                {"session_id": 4, "started_at": datetime(2026, 11, 30, 17),
                 "ended_at": datetime(2026, 11, 30, 16)}]
    series = StudyAnalyticsService.allocate(first, today, zone, [session], segments)
    assert series[date(2026, 11, 30)].active_seconds == 600
    assert series[today].active_seconds == 900
    assert series[today].labels[1]["seconds"] == series[today].labels[5]["seconds"] == 900

    monkeypatch.setattr(StudyAnalyticsService, "daily", lambda *args, **kwargs: series)
    chart = HeatmapService.build(1, today, zone, "30", date(2026, 11, 30))
    assert chart["seconds"] == 1500 and chart["active_days"] == 2
    assert chart["selected"].sessions[4]["seconds_today"] == 600
    assert sum(cell is not None for week in chart["weeks"] for cell in week["cells"]) == 30
    assert [intensity(seconds) for seconds in (0, 1, 1799, 1800, 3600, 7200)] == [0, 1, 1, 2, 3, 4]
    assert period_start(date(2028, 2, 29), "year") == date(2027, 3, 1)
