from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.material_repository import MaterialRepository
from app.repositories.summary_repository import SummaryRepository
from app.routes.archive_access import archive_access, owned_archive
from app.routes.entry_dialog import form_saved, fragment_requested
from app.services.document_processing_service import extract_pages
from app.services.material_service import MaterialService
from app.services.summary_service import SummaryService


materials_bp = Blueprint("materials", __name__, url_prefix="/materials")


def _owned_material(material_id):
    material = MaterialRepository.find_by_id(g.user.user_id, material_id)
    if material is None:
        abort(404)
    return material


def _documents_url(archive_id):
    return url_for("archives.detail", archive_id=archive_id, section="documents")


@materials_bp.get("/")
@archive_access
def index():
    return redirect(url_for("archives.index"))


@materials_bp.route("/upload", methods=["GET", "POST"])
@materials_bp.route("/<int:material_id>/edit", methods=["GET", "POST"])
@archive_access
def edit(material_id=None):
    material = _owned_material(material_id) if material_id is not None else None
    archive_id = material.archive_id if material else request.args.get("archive_id", type=int)
    if archive_id is None:
        flash("Open an archive to upload a document.")
        return redirect(url_for("archives.index"))
    archive = owned_archive(archive_id)
    if archive.is_archived:
        abort(409, description="Restore the archive to change its documents.")
    user_id = g.user.user_id
    status = 200
    if request.method == "POST":
        title, description = request.form.get("title", ""), request.form.get("description", "")
        try:
            if material:
                MaterialService.update(material, request.form.get("archive_id", archive_id), title, description)
            else:
                material_id = MaterialService.upload(user_id, archive_id, title, description, request.files.get("document"))
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Document saved.", "success")
            if fragment_requested():
                return form_saved()
            return redirect(url_for("materials.open_document", material_id=material_id))
    return render_template("materials/upload.html", material=material, archive=archive,
                           folders=ArchiveRepository.find_all(user_id) if material else [],
                           dialog=fragment_requested()), status


@materials_bp.get("/<int:material_id>")
@archive_access
def open_document(material_id):
    material = _owned_material(material_id)
    archive = owned_archive(material.archive_id)
    pages, problem = [], None
    pdf = material.mime_type == "application/pdf"
    pdf_available = False
    try:
        path = MaterialService.storage_path(material.stored_filename)
        if not path.is_file():
            raise ValueError("The stored document is unavailable.")
        pdf_available = pdf
        pages = extract_pages(path)
    except ValueError as error:
        problem = str(error)
    return render_template("materials/reader.html", material=material, archive=archive, pages=pages, problem=problem,
                           pdf=pdf, pdf_available=pdf_available, dialog=fragment_requested(), wide_dialog=True), {
        "Cache-Control": "private, no-store",
    }


@materials_bp.get("/<int:material_id>/download")
@materials_bp.get("/<int:material_id>/inline", defaults={"inline": True}, endpoint="inline_pdf")
@archive_access
def download(material_id, inline=False):
    material = _owned_material(material_id)
    owned_archive(material.archive_id)
    try:
        path = MaterialService.storage_path(material.stored_filename)
    except ValueError:
        abort(404)
    if not path.is_file():
        abort(404)
    if inline and material.mime_type != "application/pdf":
        abort(404)
    response = send_file(path, as_attachment=not inline, download_name=material.original_filename,
                         mimetype=material.mime_type)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'self'; object-src 'none'"
    return response


@materials_bp.post("/<int:material_id>/delete")
@archive_access
def delete(material_id):
    material = _owned_material(material_id)
    try:
        MaterialService.delete(material)
    except ValueError as error:
        abort(409, description=str(error))
    flash("Document removed.", "success")
    return redirect(_documents_url(material.archive_id))


@materials_bp.route("/<int:material_id>/summary", methods=["GET", "POST"])
@materials_bp.post("/<int:material_id>/summary/preview", defaults={"preview": True})
@archive_access
def summary(material_id, preview=False):
    material = _owned_material(material_id)
    archive = owned_archive(material.archive_id)
    existing = SummaryRepository.find_by_material(g.user.user_id, material_id)
    draft = existing["body"] if existing else {"title": material.title}
    token = ""
    status = 200
    if request.method == "POST":
        if archive.is_archived:
            abort(409, description="Restore the archive to change its summaries.")
        try:
            if preview:
                draft, token = SummaryService.preview(material)
            else:
                SummaryService.save(material, request.form)
                flash("Summary saved.", "success")
                return redirect(url_for("materials.summary", material_id=material_id))
        except ValueError as error:
            flash(str(error), "error")
            status = 400
            if not preview:
                token = request.form.get("draft_token", "")
                draft = dict(draft, title=request.form.get("title", ""), overview=request.form.get("overview", ""),
                             **{field: request.form.get(field, "").splitlines()
                                for field in ("key_concepts", "definitions", "takeaways")})
    response = render_template("materials/summary.html", material=material, archive=archive,
                               existing=existing, draft=draft, token=token,
                               can_generate=current_app.config["LOCAL_SUMMARIES_ENABLED"])
    return response, status, {"Cache-Control": "private, no-store"}


@materials_bp.post("/<int:material_id>/summary/delete")
@archive_access
def delete_summary(material_id):
    material = _owned_material(material_id)
    try:
        SummaryService.delete(material)
    except ValueError as error:
        abort(409, description=str(error))
    flash("Summary removed.", "success")
    return redirect(_documents_url(material.archive_id))
