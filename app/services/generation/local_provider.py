from collections import Counter
import re

from app.services.generation.base import StudyGenerationProvider


STOPWORDS = set("""
    about above after again also because before between could during every first from
    have into just like more most much only other over same should some than that their
    them then there these they this those through under using very what when where
    which while will with would your
""".split())


def _terms(text):
    return [word for word in re.findall(r"[^\W\d_]{4,}", text.casefold()) if word not in STOPWORDS]


class LocalExtractiveProvider(StudyGenerationProvider):
    def summarize(self, source_content):
        sentences = []
        for page in source_content["pages"]:
            text = " ".join(page["text"].split())
            for sentence in re.split(r"(?<=[.!?。！？])\s+", text):
                if 10 <= len(sentence) <= 500:
                    sentences.append((page["page"], sentence))
        if not sentences:
            raise ValueError("There is too little sentence-length text for a local summary. You can write one manually.")

        frequencies = Counter(word for _, sentence in sentences for word in _terms(sentence))
        ranked = sorted(enumerate(sentences), key=lambda pair: -sum(
            frequencies[word] for word in set(_terms(pair[1][1]))
        ) / max(1, len(_terms(pair[1][1]))) ** 0.5)
        selected = []
        used = set()
        for position, (page, sentence) in ranked:
            if sentence.casefold() not in used:
                selected.append((position, page, sentence))
                used.add(sentence.casefold())
            if len(selected) == 5:
                break
        excerpts = sorted(selected)
        return {
            "title": source_content["title"][:150],
            "overview": " ".join(sentence for _, _, sentence in excerpts),
            "key_concepts": [word for word, _ in frequencies.most_common(8) if len(word) <= 200],
            "definitions": [],
            "takeaways": [sentence for _, _, sentence in excerpts],
            "source_references": sorted({page for _, page, _ in excerpts}),
        }

    def generate_flashcards(self, source_content, count):
        raise NotImplementedError("Flashcard generation is planned for Day 5.")

    def generate_quiz(self, source_content, count):
        raise NotImplementedError("Quiz generation is planned for Day 5.")
