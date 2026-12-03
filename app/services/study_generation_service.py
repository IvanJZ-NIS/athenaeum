from uuid import uuid4

from flask import current_app

from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.material_repository import MaterialRepository
from app.repositories.note_repository import NoteRepository
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import utc_now
from app.repositories.summary_repository import SummaryRepository
from app.services.archive_service import ArchiveService
from app.services.document_processing_service import extract_pages
from app.services.generation.contracts import validate_candidates, validate_summary
from app.services.generation.local_provider import LocalExtractiveProvider
from app.services.material_service import MaterialService
from app.services.quiz_service import QuizService
from app.services.study_tokens import issue, read


def preview_summary(title, pages):
    if not current_app.config["LOCAL_SUMMARIES_ENABLED"]:
        raise ValueError("Local summary generation is disabled.")
    source_content = {"title": title, "pages": pages}
    draft = LocalExtractiveProvider().summarize(source_content)
    return validate_summary(draft, allowed_pages={page["page"] for page in pages})


class StudyGenerationService:
    MAX_COUNT = 10
    MAX_SOURCE_CHARS = 30_000

    @staticmethod
    def _source(user_id, archive_id, kind, source_id):
        if kind == "document":
            item = MaterialRepository.find_by_id(user_id, source_id)
        elif kind == "note":
            item = NoteRepository.find_by_id(user_id, source_id)
        elif kind == "summary":
            summary = SummaryRepository.find_by_id(user_id, archive_id, source_id)
            if summary:
                body = summary["body"]
                return body["title"], body
            item = None
        else:
            item = None
        if item is None or item.archive_id != archive_id:
            raise ValueError("Choose an available source from this archive.")
        return item.title, item.stored_filename if kind == "document" else item.content

    @classmethod
    def preview(cls, user_id, archive_id, kind, source_id, count, *, quiz):
        if not current_app.config["LOCAL_STUDY_GENERATION_ENABLED"]:
            raise ValueError("Local study generation is disabled. Create questions manually.")
        if type(count) is not int or not 1 <= count <= cls.MAX_COUNT:
            raise ValueError(f"Choose between 1 and {cls.MAX_COUNT} questions.")
        title, content = cls._source(user_id, archive_id, kind, source_id)
        if kind == "document":
            pages = extract_pages(MaterialService.storage_path(content))
        else:
            if kind == "summary":
                content = "\n".join([content["overview"], *content["definitions"], *content["takeaways"]])
            pages = [{"page": None, "text": content}]
        bounded = []
        remaining = cls.MAX_SOURCE_CHARS
        for page in pages:
            if not remaining:
                break
            original = page["text"]
            snippet = original[:remaining]
            if len(snippet) < len(original):
                snippet = snippet.rpartition(" ")[0]
                # A clipped sentence could give a misleading answer.
                end = max(snippet.rfind(mark) for mark in ".!?。！？")
                snippet = snippet[:end + 1]
            bounded.append({"page": page["page"], "text": snippet, "label": page.get("label")})
            remaining -= min(remaining, len(original))
        source = {"title": title, "pages": bounded}
        provider = LocalExtractiveProvider()
        if quiz:
            candidates = provider.generate_quiz(source, count)
        else:
            candidates = provider.generate_flashcards(source, count)
        allowed = {page["page"] for page in bounded if page["page"] is not None}
        candidates = validate_candidates(candidates, count, quiz=quiz, allowed_pages=allowed)
        labels = {page["page"]: page["label"] for page in bounded if page["label"]}
        token = issue("study-generation", {
            "user_id": user_id, "archive_id": archive_id, "kind": kind, "source_id": source_id, "title": title,
            "id": uuid4().hex, "quiz": quiz, "pages": [candidate.get("source_reference") for candidate in candidates],
            "locations": [labels.get(candidate.get("source_reference")) for candidate in candidates],
        })
        return candidates, token

    @classmethod
    def approve(cls, user_id, archive_id, target, token, retained, *, quiz):
        draft = read("study-generation", token, user_id)
        if draft["archive_id"] != archive_id or draft["quiz"] != quiz:
            raise ValueError("Open the original draft form.")
        if not retained or any(type(index) is not int or not 0 <= index < len(draft["pages"]) for index in retained):
            raise ValueError("Keep at least one question from the preview.")
        candidates = validate_candidates(list(retained.values()), len(retained), quiz=quiz, allowed_pages=set())
        key = "quiz_id" if quiz else "deck_id"
        target_id = target[key]
        with ArchiveService.atomic_edit(user_id, archive_id, target["archive_id"]):
            cls._source(user_id, archive_id, draft["kind"], draft["source_id"])
            current = Quizzes.quiz(user_id, target_id, lock=True) if quiz else Cards.deck(user_id, target_id, lock=True)
            if not current:
                raise ValueError("The target no longer exists.")
            repository = Quizzes if quiz else Cards
            if repository.has_draft(user_id, target_id, draft["id"]):
                return
            if quiz:
                QuizService.check_capacity(Quizzes.questions(user_id, target_id, lock=True), len(candidates))
            now = utc_now()
            for index, candidate in zip(retained, candidates):
                source = {"kind": draft["kind"], "id": draft["source_id"], "archive_id": archive_id,
                          "title": draft["title"], "page": draft["pages"][index], "provider": "local-extractive",
                          "location": (draft.get("locations") or [None] * len(draft["pages"]))[index],
                          "draft_id": draft["id"]}
                if quiz:
                    Quizzes.add_question(user_id, target_id, candidate, source)
                else:
                    Cards.add_card(user_id, target_id, candidate, now, source)
