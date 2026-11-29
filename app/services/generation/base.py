from abc import ABC, abstractmethod


class StudyGenerationProvider(ABC):
    """Providers receive bounded source text and return drafts for validation and approval."""

    @abstractmethod
    def summarize(self, source_content):
        ...

    @abstractmethod
    def generate_flashcards(self, source_content, count):
        ...

    @abstractmethod
    def generate_quiz(self, source_content, count):
        ...
