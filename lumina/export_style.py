"""Presentation values shared by the executive exports."""

from collections import Counter
from datetime import date
import re


PRIMARY = "6366F1"
TEAL = "0D9488"
INK = "26334D"
BACKGROUND = "F5F8FC"
CARD = "FFFFFF"
BORDER = "E2E8F0"
SECONDARY = "64748B"
PALE_PRIMARY = "EEF0FF"
PALE_TEAL = "EAF8F5"

ALERT_COLORS = {
    "CRITICAL": "DC5266",
    "HIGH": "EA9149",
    "MEDIUM": "DDB64C",
    "LOW": "39A984",
    "INFO": "8496B0",
}
ALERT_FILLS = {
    "CRITICAL": "FCEFF1",
    "HIGH": "FFF2E9",
    "MEDIUM": "FFF8E3",
    "LOW": "EAF8F3",
    "INFO": "EFF3F8",
}
STATUS = {
    "yes": "Aplica",
    "partial": "Aplicación parcial",
    "pending": "Por confirmar",
    "no": "Fuera de alcance",
}
MODE = {"local": "Local", "gemini": "Gemini", "mixed": "Mixto", "auto": "Automático"}
DATASET = {"synthetic": "Sintético", "public": "Público", "official": "Oficial", "unspecified": "Por confirmar"}

_INVALID_XML = re.compile(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]")


def xml_text(value: str) -> str:
    return _INVALID_XML.sub("", value)


def shown(value) -> str:
    return str(value) if value is not None and value != "" else "Sin dato"


def date_cell(value):
    """Use dates Excel can represent faithfully, keeping other inputs unchanged."""
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            return value
        if parsed >= date(1900, 3, 1):
            return parsed
    return value


def question_lines(questions: list[dict]) -> str:
    return "\n".join(f"{shown(item.get('ask_to'))} · {item['question']}" for item in questions)


def source_label(evidence: dict) -> str:
    parts = [evidence.get("file"), f"pág. {evidence['page']}" if evidence.get("page") is not None else None,
             evidence.get("section")]
    return " · ".join(map(str, filter(None, parts)))


def metrics(records: list[dict]) -> tuple[dict, Counter, Counter, Counter]:
    alerts = Counter(row.get("alert_level") for row in records)
    brands = Counter(shown(row.get("brand")) for row in records)
    statuses = Counter(row.get("applies_to_company") for row in records)
    counts = {
        "Mandatos analizados": len(records),
        "Críticas y altas": alerts["CRITICAL"] + alerts["HIGH"],
        "Alcance por confirmar": statuses["pending"],
        "Penalizaciones documentadas": sum(bool(row.get("penalty", {}).get("stated")) for row in records),
        "Mandatos con contradicciones": sum(bool(row.get("discrepancies")) for row in records),
        "Preguntas abiertas": sum(len(row.get("open_questions", [])) for row in records),
    }
    return counts, alerts, brands, statuses
