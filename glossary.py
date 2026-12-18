"""Per-game glossary: an "original -> translation" list for each game.

In config.json:
    "glossaries": {"Elden Ring": {"Tarnished": "Lekeli", "Erdtree": "Erdtree"}},
    "active_glossary": "Elden Ring"      # "" = no glossary

Claude gets the list as part of its system prompt. With Google Translate the terms are swapped
for placeholders before translating and replaced with the glossary translations afterwards.
"""
import re


def active_terms(settings) -> dict:
    name = settings.get("active_glossary") or ""
    terms = (settings.get("glossaries") or {}).get(name) or {}
    return {k.strip(): (v or "").strip() for k, v in terms.items() if k and k.strip()}


def _pattern(term: str):
    # Word boundary: the term "Ash" must not match inside "Ashen"
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def terms_in_text(text: str, terms: dict) -> dict:
    """Terms that appear in the text (longest first; keeps the Claude prompt short)."""
    return {k: v for k, v in sorted(terms.items(), key=lambda kv: -len(kv[0])) if _pattern(k).search(text)}


def claude_instructions(terms: dict) -> str:
    if not terms:
        return ""
    lines = "\n".join(f"- {k} => {v or k}" for k, v in terms.items())
    return ("\n\nGame glossary (always translate these terms exactly like this; "
            "if the translation is the same as the original, leave it untranslated):\n" + lines)


_PLACEHOLDER = "ZQX{}XQZ"
_PLACEHOLDER_BACK = re.compile(r"Z\s*Q\s*X\s*(\d+)\s*X\s*Q\s*Z", re.IGNORECASE)


def insert_placeholders(text: str, terms: dict):
    """Replaces terms with placeholders the translator can't mangle. Returns (text, {no: translation})."""
    replacements = {}
    for i, (term, translation) in enumerate(sorted(terms.items(), key=lambda kv: -len(kv[0]))):
        pattern = _pattern(term)
        if pattern.search(text):
            text = pattern.sub(_PLACEHOLDER.format(i), text)
            replacements[i] = translation or term
    return text, replacements


def restore_placeholders(text: str, replacements: dict) -> str:
    if not replacements:
        return text
    return _PLACEHOLDER_BACK.sub(lambda m: replacements.get(int(m.group(1)), m.group(0)), text)
