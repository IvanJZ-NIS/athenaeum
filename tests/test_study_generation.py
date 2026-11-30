import pytest

from app.services.generation.base import StudyGenerationProvider
from app.services.generation.contracts import validate_candidates, validate_summary
from app.services.generation.local_provider import LocalExtractiveProvider


def test_extractive_summary_uses_source_sentences_and_numbered_pages():
    provider = LocalExtractiveProvider()
    text = "Virtue develops through practice. Repeated practice builds habits."
    draft = provider.summarize({"title": "Ethics", "pages": [{"page": 4, "text": text}]})
    result = validate_summary(draft, allowed_pages={4})
    assert result["overview"] == text
    assert "practice" in result["key_concepts"]
    assert result["source_references"] == [4]
    assert result["definitions"] == []
    with pytest.raises(ValueError, match="source reference"):
        validate_summary(draft, allowed_pages={1, 2})
    with pytest.raises(ValueError, match="Overview"):
        validate_summary(draft | {"overview": ""})


def test_local_provider_returns_only_source_words_and_real_page_references():
    with pytest.raises(TypeError):
        StudyGenerationProvider()
    provider = LocalExtractiveProvider()
    source = {"title": "Ethics", "pages": [
        {"page": 2, "text": "Virtue develops through practice."},
        {"page": 4, "text": "Reflection helps learners remember their lessons."},
    ]}
    cards = validate_candidates(provider.generate_flashcards(source, 2), 2, allowed_pages={2, 4})
    quizzes = validate_candidates(provider.generate_quiz(source, 2), 2, quiz=True, allowed_pages={2, 4})
    for card, quiz, page in zip(cards, quizzes, source["pages"]):
        assert card["source_reference"] == quiz["source_reference"] == page["page"]
        assert card["answer"] in page["text"]
        assert quiz["choices"][quiz["correct_choice_index"]] == card["answer"]
    with pytest.raises(ValueError, match="too few"):
        provider.generate_flashcards(source, 3)


def test_flashcard_contract_rejects_duplicate_questions_and_wrong_counts():
    candidate = {"question": "What is virtue?", "answer": "A disposition.", "source_reference": 1}
    assert validate_candidates([candidate], 1, allowed_pages={1})[0]["answer"] == "A disposition."
    with pytest.raises(ValueError, match="Duplicate"):
        validate_candidates([candidate, candidate | {"question": " what  is virtue? "}], 2)
    with pytest.raises(ValueError, match="requested number"):
        validate_candidates([candidate], 51)
    with pytest.raises(ValueError, match="Answer"):
        validate_candidates([candidate | {"answer": 42}], 1)


def test_quiz_contract_requires_distinct_choices_and_a_valid_index():
    candidate = {"question": "Which choice names a virtue?", "choices": ["Fairness", "Velocity"],
                 "correct_choice_index": 0, "explanation": "Fairness is a virtue."}
    assert validate_candidates([candidate], 1, quiz=True)[0]["correct_choice_index"] == 0
    with pytest.raises(ValueError, match="answer index"):
        validate_candidates([candidate | {"correct_choice_index": True}], 1, quiz=True)
    with pytest.raises(ValueError, match="distinct"):
        validate_candidates([candidate | {"choices": ["Fairness", "fairness"]}], 1, quiz=True)
