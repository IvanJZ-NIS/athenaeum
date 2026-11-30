"""Validate study data at the application boundary, independently of the provider."""


def _text(value, label, limit, *, optional=False):
    if type(value) is not str:
        raise ValueError(f"{label} must be text.")
    value = value.strip()
    if (not value and not optional) or len(value) > limit:
        raise ValueError(f"{label} must contain {'at most ' if optional else '1–'}{limit} characters.")
    return value


def _list(value, label, maximum):
    if type(value) is not list or len(value) > maximum:
        raise ValueError(f"{label} must be a list of at most {maximum} entries.")
    return value


def _reference(value, *, allowed_pages=None):
    if type(value) is not int or value <= 0 or (allowed_pages is not None and value not in allowed_pages):
        raise ValueError("A source reference must identify a page in the document.")
    return value


def validate_summary(data, *, allowed_pages=None):
    if type(data) is not dict:
        raise ValueError("A summary must be an object.")
    refs = _list(data.get("source_references", []), "Source references", 20)
    return {
        "title": _text(data.get("title"), "Title", 150),
        "overview": _text(data.get("overview"), "Overview", 4000),
        "key_concepts": [_text(item, "Concept", 200) for item in _list(data.get("key_concepts", []), "Concepts", 15)],
        "definitions": [_text(item, "Definition", 400) for item in _list(data.get("definitions", []), "Definitions", 15)],
        "takeaways": [_text(item, "Takeaway", 500) for item in _list(data.get("takeaways", []), "Takeaways", 15)],
        "source_references": sorted({_reference(ref, allowed_pages=allowed_pages) for ref in refs}),
    }


def validate_candidates(data, count, *, quiz=False, allowed_pages=None):
    """Validate manual questions and provider drafts before they can be saved."""
    if type(count) is not int or not 1 <= count <= 50 or type(data) is not list or len(data) != count:
        raise ValueError("Provide the requested number of questions (1–50).")
    questions = set()
    validated = []
    for item in data:
        if type(item) is not dict:
            raise ValueError("Every question must be an object.")
        question = _text(item.get("question"), "Question", 500)
        normalized = " ".join(question.casefold().split())
        if normalized in questions:
            raise ValueError("Duplicate questions are not allowed.")
        questions.add(normalized)
        candidate = {
            "question": question,
            "explanation": _text(item.get("explanation", ""), "Explanation", 2000, optional=True),
        }
        ref = item.get("source_reference")
        if ref is not None:
            candidate["source_reference"] = _reference(ref, allowed_pages=allowed_pages)
        if quiz:
            choices = [_text(choice, "Answer choice", 300) for choice in _list(item.get("choices"), "Choices", 6)]
            index = item.get("correct_choice_index")
            if len(choices) < 2 or len({choice.casefold() for choice in choices}) != len(choices):
                raise ValueError("Provide at least two distinct answer choices.")
            if type(index) is not int or not 0 <= index < len(choices):
                raise ValueError("The correct answer index must point to a choice.")
            candidate.update(choices=choices, correct_choice_index=index)
        else:
            candidate["answer"] = _text(item.get("answer"), "Answer", 1500)
        validated.append(candidate)
    return validated


def validate_study_metadata(title, description):
    return _text(title, "Name", 150), _text(description, "Description", 4000, optional=True)
