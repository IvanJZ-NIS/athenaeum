from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.note_repository import NoteRepository
from app.routes.archive_access import archive_access, owned_archive
from app.services.note_service import NoteService


notes_bp = Blueprint("notes", __name__, url_prefix="/notes")


def _owned_note(note_id):
    note = NoteRepository.find_by_id(g.user.user_id, note_id)
    if note is None:
        abort(404)
    return note


@notes_bp.get("/")
@archive_access
def index():
    return redirect(url_for("archives.index"))


@notes_bp.get("/<int:note_id>")
@archive_access
def detail(note_id):
    note = _owned_note(note_id)
    return render_template("notes/details.html", note=note, archive=owned_archive(note.archive_id))


@notes_bp.route("/create", methods=["GET", "POST"])
@notes_bp.route("/<int:note_id>/edit", methods=["GET", "POST"])
@archive_access
def edit(note_id=None):
    note = _owned_note(note_id) if note_id is not None else None
    archive_id = note.archive_id if note else request.args.get("archive_id", type=int)
    if archive_id is None:
        flash("Open an archive to create a folio.")
        return redirect(url_for("archives.index"))
    archive = owned_archive(archive_id)
    if archive.is_archived:
        abort(409, description="Restore the archive to change its folios.")
    user_id = g.user.user_id
    status = 200
    if request.method == "POST":
        try:
            destination = request.form.get("archive_id", archive_id) if note else archive_id
            note_id = NoteService.save(user_id, destination,
                                       request.form.get("title", ""), request.form.get("content", ""), note=note)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Folio saved.", "success")
            return redirect(url_for("notes.detail", note_id=note_id))
    return render_template("notes/form.html", note=note, archive=archive,
                           folders=ArchiveRepository.find_all(user_id) if note else []), status


@notes_bp.post("/<int:note_id>/pin")
@archive_access
def pin(note_id):
    note = _owned_note(note_id)
    try:
        NoteService.toggle_pin(note)
    except ValueError as error:
        abort(409, description=str(error))
    return redirect(url_for("archives.detail", archive_id=note.archive_id, section="notes"))


@notes_bp.post("/<int:note_id>/delete")
@archive_access
def delete(note_id):
    note = _owned_note(note_id)
    try:
        NoteService.delete(note)
    except ValueError as error:
        abort(409, description=str(error))
    flash("Folio removed.", "success")
    return redirect(url_for("archives.detail", archive_id=note.archive_id, section="notes"))
