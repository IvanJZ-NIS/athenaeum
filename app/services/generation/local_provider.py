from collections import Counter
import re

from app.services.generation.base import StudyGenerationProvider


STOPWORDS = set("""
    about above after again also because before between could during every first from
    have into just like more most much only other over same should some than that their
    them then there these they this those through under using very what when where
    which while will with would your
""".split())
SENTENCE_BREAK = re.compile(r"(?<=[.!?。！？])\s+")


def _terms(text):
    return [word for word in re.findall(r"[^\W\d_]{4,}", text.casefold()) if word not in STOPWORDS]


class LocalExtractiveProvider(StudyGenerationProvider):
    def summarize(self, source_content):
        sentences = []
        for page in source_content["pages"]:
            text = " ".join(page["text"].split())
            for sentence in SENTENCE_BREAK.split(text):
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
        return self._cloze(source_content, count, quiz=False)

    def generate_quiz(self, source_content, count):
        return self._cloze(source_content, count, quiz=True)

    @staticmethod
    def _cloze(source_content, count, *, quiz):
        pages = source_content.get("pages", [])
        terms = Counter(term for page in pages for term in _terms(page["text"]))
        candidates = []
        seen = set()
        for page in pages:
            for sentence in SENTENCE_BREAK.split(" ".join(page["text"].split())):
                if not 24 <= len(sentence) <= 450:
                    continue
                matches = [match for match in re.finditer(r"[^\W\d_]{4,}", sentence)
                           if match.group().casefold() in terms]
                if not matches:
                    continue
                match = max(matches, key=lambda item: (terms[item.group().casefold()], len(item.group())))
                answer = match.group()
                blanked = re.sub(r"(?<!\w)" + re.escape(answer) + r"(?!\w)", "____", sentence,
                                 flags=re.IGNORECASE)
                question = f"Fill in the missing word: {blanked}"
                if question.casefold() in seen:
                    continue
                candidate = {"question": question, "explanation": sentence}
                if page["page"] is not None:
                    candidate["source_reference"] = page["page"]
                if quiz:
                    present = set(_terms(sentence))
                    other = [term for term in terms if term not in present][:3]
                    if not other:
                        continue
                    choices = sorted([answer, *other], key=str.casefold)
                    candidate.update(choices=choices, correct_choice_index=choices.index(answer))
                else:
                    candidate["answer"] = answer
                seen.add(question.casefold())
                candidates.append(candidate)
                if len(candidates) == count:
                    return candidates
        raise ValueError("This source has too few usable excerpts for that count. Try fewer questions or create them manually.")
