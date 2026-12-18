"""Pluggable translation engines + cache."""
import re
from collections import OrderedDict, deque

from glossary import active_terms, claude_instructions, insert_placeholders, restore_placeholders, terms_in_text
from languages import GOOGLE_CODES, TESS_TO_GOOGLE


_SPEAKER = re.compile(r"^[A-ZÇĞİÖŞÜ][\w .'-]{0,24}:\s*$")


def clean_text(text: str) -> str:
    """Joins OCR line breaks back into sentences; this noticeably improves translation quality.
    'Word-\ncontinued' is joined, lines of the same paragraph are joined with a space,
    speaker labels like 'Name:' and blank lines stay separate."""
    lines = [s.strip(" |_~") for s in text.splitlines()]
    paragraphs, current = [], ""
    for line in lines:
        if not line:
            if current:
                paragraphs.append(current)
            current = ""
            continue
        if _SPEAKER.match(line):
            if current:
                paragraphs.append(current)
            paragraphs.append(line)
            current = ""
            continue
        if current.endswith("-") and line[:1].islower():
            current = current[:-1] + line
        else:
            current = f"{current} {line}".strip()
    if current:
        paragraphs.append(current)
    return "\n".join(re.sub(r"\s{2,}", " ", p) for p in paragraphs)


class TranslationEngine:
    name = "base"

    def translate(self, text: str) -> str:
        raise NotImplementedError


class GoogleTranslatorEngine(TranslationEngine):
    name = "google"

    def __init__(self, source="auto", target="tr", terms=None):
        from deep_translator import GoogleTranslator
        self._client = GoogleTranslator(source=source, target=target)
        self._terms = terms or {}

    def translate(self, text):
        text, replacements = insert_placeholders(text, self._terms)
        return restore_placeholders(self._client.translate(text) or "", replacements)


class ClaudeTranslatorEngine(TranslationEngine):
    name = "claude"

    def __init__(self, api_key, model="claude-haiku-5-5", target="tr", terms=None):
        import anthropic
        self._client = anthropic.Anthropic(api_key=api_key or None)  # empty = use ANTHROPIC_API_KEY
        self._model = model
        self._target = GOOGLE_CODES.get(target, target)
        self._history = deque(maxlen=4)  # recent lines, for consistent names and terms
        self._terms = terms or {}

    def translate(self, text):
        context = ""
        if self._history:
            previous = "\n".join(f"- {o} => {t}" for o, t in self._history)
            context = f"\n\nPrevious lines and their translations (for consistency, do not translate again):\n{previous}"
        response = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            temperature=0.3,
            system=(
                f"You are an experienced video game localization translator. Translate the text read from a game "
                f"screen with OCR into {self._target}.\n"
                "Rules:\n"
                "- Translate naturally and fluently, as the character would say it, not word for word; keep their tone.\n"
                "- Fix OCR errors (wrong letters, missing spaces, random symbols) from the meaning.\n"
                "- Do not translate character, place and item names; reuse the terms from earlier translations.\n"
                "- Keep 'Name:' speaker labels and the line layout.\n"
                "- If the text is meaningless noise, reply with nothing.\n"
                "- Write only the translation; no explanations, quotes or notes."
                + claude_instructions(terms_in_text(text, self._terms))
                + context
            ),
            messages=[{"role": "user", "content": text}],
        )
        translation = "".join(b.text for b in response.content if b.type == "text").strip()
        self._history.append((text, translation))
        return translation


class CachedTranslator:
    def __init__(self, engine: TranslationEngine, size=500):
        self.engine = engine
        self._cache = OrderedDict()
        self._size = size

    def translate(self, text):
        text = clean_text(text)
        if not text:
            return ""
        key = " ".join(text.split()).lower()
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        result = self.engine.translate(text)
        self._cache[key] = result
        if len(self._cache) > self._size:
            self._cache.popitem(last=False)
        return result


def create_translator(settings) -> CachedTranslator:
    terms = active_terms(settings)
    if settings.get("translation_engine") == "claude":
        engine = ClaudeTranslatorEngine(settings.get("anthropic_api_key"), settings.get("claude_model", "claude-haiku-5-5"),
                                        settings.get("target_language", "tr"), terms)
    else:
        source = TESS_TO_GOOGLE.get(settings.get("ocr_language"), "auto")
        engine = GoogleTranslatorEngine(source, settings.get("target_language", "tr"), terms)
    return CachedTranslator(engine)
