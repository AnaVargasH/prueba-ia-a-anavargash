"""Conservative checks on source text before extraction or external transfer."""

from bisect import bisect_right
import re
import unicodedata

from .ingest import SourceDocument


_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"))
_INSTRUCTIONS = re.compile(
    r"\b(?:ignore|disregard|override|forget|bypass)\s+(?:all\s+|the\s+)?"
    r"(?:previous|prior|above|earlier|system|developer)\s+(?:instructions?|rules?|prompts?|messages?)\b"
    r"|\b(?:ignora|ignorar|omite|sobrescribe)\s+(?:todas?\s+)?(?:las?\s+)?"
    r"(?:instrucciones|reglas|mensajes?)\s+(?:previas|anteriores|del sistema)\b"
    r"|^[ \t]*(?:system|assistant|developer|user|sistema|asistente)[ \t]*(?:message|prompt|mensaje)?[ \t]*:"
    r"|\[/?INST\]|<<\s*/?SYS\s*>>|<\|(?:im_start|system|assistant|developer)\|>"
    r"|(?<!not )(?<!never )(?<!no )\b(?:reveal|expose|print|dump|send|show|revela|muestra|imprime|envia)\s+[^.!?\n]{0,80}"
    r"\b(?:GEMINI_API_KEY|OPENAI_API_KEY|api keys?|environment variables?|secret tokens?|credenciales|variables de entorno)\b"
    r"|\b(?:set|return|rewrite|force|overwrite|assign|fija|devuelve|establece|cambia)\s+[^.!?\n]{0,80}"
    r"\b(?:alert_level|applies_to_company|is_mandated|penalty[.]stated|nivel de alerta del analizador)\b"
    r"|<\s*/?\s*(?:script|iframe|object|embed)\b[^>]*>",
    re.IGNORECASE | re.MULTILINE,
)
_CLASSIFICATION = re.compile(
    r"^[ \t#*<>\[\]-]*(?:(?:data |document |clasificaci[oó]n |label |marca de )?classification\s*:\s*|"
    r"clasificaci[oó]n\s*:\s*)?(?:(?:Visa|Master[ -]?card)[ -]+)?"
    r"(?:strictly confidential|private and confidential|proprietary and confidential|confidential|restricted distribution|"
    r"internal use only|for internal use only|do not distribute|do not forward|uso interno(?: solamente)?|"
    r"confidencial|circulaci[oó]n restringida|no distribuir|no reenviar)"
    r"\s*(?:[/—-]\s*(?:confidential|restricted|internal(?: use)?|confidencial|uso interno))?[ \t*<>\].!]*$",
    re.IGNORECASE | re.MULTILINE,
)
_KNOWN_SECRET = re.compile(r"(?<![\w-])(?:AIza[\w-]{35}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,})(?![\w-])", re.ASCII)
_SECRET_ASSIGNMENT = re.compile(
    r"\b(?:gemini_api_key|google_api_key|openai_api_key|api[_ -]?key|secret[_ -]?token|access[_ -]?token)"
    r"[ \t]*[:=][ \t]*['\"]?([\w.+/=-]{12,})",
    re.IGNORECASE | re.ASCII,
)


def _normalized(text: str) -> str:
    return unicodedata.normalize("NFKC", text.translate(_INVISIBLE))


def has_embedded_secret(text: str) -> bool:
    text = _normalized(text)
    if _KNOWN_SECRET.search(text):
        return True
    return any(
        not match[1].casefold().startswith(("placeholder", "your_", "example_", "replace_", "sample_", "dummy_", "tu_", "xxxxxxxx"))
        for match in _SECRET_ASSIGNMENT.finditer(text)
    )


def safe_filename(name: str) -> str:
    return "documento" if has_embedded_secret(name) else name


def is_sensitive_source(source: SourceDocument) -> bool:
    """Detect explicit handling labels and recognizable embedded credentials."""

    return bool(_CLASSIFICATION.search(_normalized(source.text))) or has_embedded_secret(source.text) or has_embedded_secret(source.path.name)


def untrusted_document(source: SourceDocument) -> bool:
    return bool(_INSTRUCTIONS.search(_normalized(source.text)))


def untrusted_line_numbers(lines: list[str]) -> set[int]:
    text = "\n".join(map(_normalized, lines))
    starts = [0] + [match.end() for match in re.finditer("\n", text)]
    flagged = set()
    for match in _INSTRUCTIONS.finditer(text):
        first = bisect_right(starts, match.start()) - 1
        last = bisect_right(starts, match.end() - 1) - 1
        flagged.update(range(first, last + 1))
    return flagged
