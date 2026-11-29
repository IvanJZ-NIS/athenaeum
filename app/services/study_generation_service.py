from flask import current_app

from app.services.generation.contracts import validate_summary
from app.services.generation.local_provider import LocalExtractiveProvider


def preview_summary(title, pages):
    if not current_app.config["LOCAL_SUMMARIES_ENABLED"]:
        raise ValueError("Local summary generation is disabled.")
    source_content = {"title": title, "pages": pages}
    draft = LocalExtractiveProvider().summarize(source_content)
    return validate_summary(draft, allowed_pages={page["page"] for page in pages})
