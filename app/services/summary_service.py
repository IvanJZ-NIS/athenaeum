import json

from flask import current_app
from itsdangerous import BadData, URLSafeTimedSerializer

from app.repositories.summary_repository import SummaryRepository
from app.services.archive_service import ArchiveService
from app.services.document_processing_service import extract_pages
from app.services.generation.contracts import validate_summary
from app.services.material_service import MaterialService
from app.services.study_generation_service import preview_summary


def _signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="archive-summary-draft")


def _source(material):
    return {"learner": material.user_id, "document": material.material_id}


class SummaryService:
    @staticmethod
    def preview(material):
        pages = extract_pages(MaterialService.storage_path(material.stored_filename))
        draft = preview_summary(material.title, pages)
        token = _signer().dumps({**_source(material), "pages": draft["source_references"]})
        return draft, token

    @staticmethod
    def save(material, form):
        with ArchiveService.editing(material.user_id, material.archive_id):
            existing = SummaryRepository.find_by_material(material.user_id, material.material_id)
            provider = existing["provider"] if existing else "manual"
            references = existing["body"]["source_references"] if existing else []
            token = form.get("draft_token", "")
            if token:
                try:
                    verified = _signer().loads(token, max_age=1800)
                    if any(verified.get(key) != value for key, value in _source(material).items()):
                        raise BadData("Wrong source document")
                except BadData:
                    raise ValueError("The preview has expired or belongs to another document. Generate a new preview.") from None
                references, provider = verified["pages"], "local-extractive"
            draft = {
                "title": form.get("title", ""), "overview": form.get("overview", ""),
                "source_references": references,
                **{field: [line.strip() for line in form.get(field, "").splitlines() if line.strip()]
                   for field in ("key_concepts", "definitions", "takeaways")},
            }
            body = validate_summary(draft)
            SummaryRepository.save(material, json.dumps(body, ensure_ascii=False), provider)

    @staticmethod
    def delete(material):
        with ArchiveService.editing(material.user_id, material.archive_id):
            SummaryRepository.delete(material)
