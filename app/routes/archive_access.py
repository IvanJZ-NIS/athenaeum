from functools import wraps

from flask import abort, g, make_response, render_template

from app.repositories.archive_repository import ArchiveRepository
from app.utils.decorators import learner_required


def archive_access(view):
    @wraps(view)
    @learner_required
    def wrapped(*args, **kwargs):
        if not ArchiveRepository.is_ready():
            return render_template("archives/setup.html"), 503
        response = make_response(view(*args, **kwargs))
        response.headers["Cache-Control"] = "private, no-store"
        return response

    return wrapped


def owned_archive(archive_id):
    if isinstance(archive_id, int) and 1 <= archive_id <= 2**32 - 1:
        archive = ArchiveRepository.find_by_id(g.user.user_id, archive_id)
        if archive is not None:
            return archive
    abort(404)
