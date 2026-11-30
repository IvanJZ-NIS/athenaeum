from functools import wraps

from flask import g, make_response, render_template

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.study_repositories import StudySessionRepository, planner_ready
from app.services.planner_time import DEFAULT_ZONE, zone_for
from app.utils.decorators import learner_required


def planner_access(view):
    @learner_required
    @wraps(view)
    def wrapped(*args, **kwargs):
        tracker_ready, archive_ready = planner_ready(), ArchiveRepository.is_ready()
        if not tracker_ready or not archive_ready:
            response = make_response(render_template("planner/setup.html",
                                                     tracker_ready=tracker_ready, archive_ready=archive_ready), 503)
        else:
            g.planner_zone = zone_for(StudySessionRepository.timezone(g.user.user_id) or DEFAULT_ZONE)
            response = make_response(view(*args, **kwargs))
        response.headers["Cache-Control"] = "private, no-store"
        return response

    return wrapped
