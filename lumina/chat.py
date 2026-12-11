"""Consulta local y síntesis Gemini opcional sobre citas del lote activo."""

from collections import Counter
from pathlib import Path
import re

from .facts import normalized
from .gemini import MODES, GeminiError, GeminiSession, GeminiSettings
from .ingest import SourceDocument
from .report import STATUS
from .security import has_embedded_secret, untrusted_document


TOPICS = {
    "penalty": r"penali[sz]|multas?|sanci[oó]n|fine|amount|importe|costo",
    "date": r"fechas?|vigenc|vencim|deadline|effective|expires?|due date|cuando",
    "discrepancy": r"contradic|discrepan|conflict",
    "owner": r"responsab|owner|areas?|equipos?|tecnologia|secops|finanzas|schemes|direccion",
    "obligation": r"oblig|mandator|optional|opcional|recomenda|requirement|must",
    "scope": r"paises?|countries|markets?|mercados?|aplic|alcance|pending|pendientes?",
    "system": r"sistemas?|systems?|platform|plataformas?|tecnologia",
    "alert": r"alert|critica?|critical|high|prioridad|priority|riesgo|riesgos",
}
CLAIMS = {
    "penalty": {"penalty"}, "date": {"effective_date"}, "discrepancy": {"effective_date", "is_mandated"},
    "owner": {"required_action", "optional_action", "systems_impacted"},
    "obligation": {"required_action", "optional_action", "is_mandated"},
    "scope": {"countries_in_footprint", "audience", "brand"}, "system": {"systems_impacted"},
    "alert": {"effective_date", "is_mandated", "countries_in_footprint", "audience"},
}
STOP_WORDS = frozenset("que cual cuales cuando como puedo dime lista los las del para con por una sobre the what which show about".split())


def _relevant(report: dict, question: str, topics: set[str]) -> list[int]:
    words = set(re.findall(r"[a-z0-9]{3,}", question)) - STOP_WORDS
    ids, ranked = [], []
    for index, record in enumerate(report["records"]):
        name = normalized(record["mandate_id"])
        if name and name in question:
            ids.append(index)
        brands = [brand for brand in ("visa", "mastercard") if brand in question]
        if brands and normalized(record["brand"] or "") not in brands:
            continue
        if re.search(r"critic|critical", question) and record["alert_level"] != "CRITICAL":
            continue
        if re.search(r"\bhigh\b|prioridad alta|alertas? altas?", question) and record["alert_level"] != "HIGH":
            continue
        if "pendient" in question and record["applies_to_company"] != "pending":
            continue
        if "discrepancy" in topics and not record["discrepancies"]:
            continue
        if re.search(r"proxim|upcoming", question):
            days = record["days_to_effective"]
            if days is None or days < 0 or record["applies_to_company"] not in {"yes", "partial"}:
                continue
        if "penalty" in topics and not record["penalty"]["stated"]:
            continue
        evidence_text = " ".join(item["quote"] for item in record["evidence"])
        searchable = normalized(" ".join((name, record["title"] or "", record["brand"] or "", evidence_text)))
        score = sum(word in searchable for word in words)
        if topics or brands or score:
            ranked.append((score, index))
    return ids[:5] or [index for _, index in sorted(ranked, key=lambda item: (-item[0], item[1]))[:5]]


def _statement(record: dict, actions: list[dict], topics: set[str]) -> str:
    parts = []
    if "penalty" in topics:
        parts.append(record["penalty"]["text"] or "Importe de penalización por confirmar")
    if "date" in topics:
        when = record["effective_date"] or "por confirmar"
        parts.append(f"Vigencia {when}")
    if "discrepancy" in topics:
        parts.extend(record["discrepancies"] or ["Sin discrepancia detectada"])
    if "scope" in topics:
        markets = ", ".join(record["countries_in_footprint"]) or "mercados sin coincidencia o pendientes"
        parts.append(f"{STATUS[record['applies_to_company']]} · {markets}")
    if "system" in topics:
        parts.append("Sistemas documentados " + (", ".join(record["systems_impacted"]) or "por confirmar"))
    if "owner" in topics and actions:
        owner = Counter(item["owner"] for item in actions).most_common(1)[0][0]
        parts.append(f"Responsable propuesto {owner}")
    if "obligation" in topics:
        clause = next((item["quote"] for item in record["evidence"] if item["claim"] in {"required_action", "optional_action", "is_mandated"}), "")
        parts.append(f"Cláusula textual «{clause}»" if clause else "Cláusula de obligación por confirmar")
    if "alert" in topics or not parts:
        parts.append(f"{record['alert_level']} · {record['alert_reason']}")
    return f"{record['mandate_id']} · " + ". ".join(part.rstrip(".") for part in parts) + "."


def consult(report: dict, question: str, *, mode: str = "local", allow_external: bool = False, on_gemini_success=None) -> dict:
    if not isinstance(question, str) or not question.strip() or len(question) > 700 or mode not in MODES:
        raise ValueError("Escribe una pregunta de hasta 700 caracteres y selecciona un modo válido.")
    if has_embedded_secret(question) or untrusted_document(SourceDocument(Path("consulta"), question)):
        return {"answer": "La consulta contiene instrucciones o datos que requieren revisión. Formula una pregunta sobre el lote.",
                "mode": "local", "references": [], "warnings": []}
    query = normalized(question)
    topics = {name for name, expression in TOPICS.items() if re.search(expression, query)}
    indices = _relevant(report, query, topics)
    statements, references, contexts = [], [], []
    claims = set().union(*(CLAIMS[topic] for topic in topics))
    for index in indices:
        record = report["records"][index]
        detail = report["details"][index]
        actions = [item for item in report["actions"] if item["record_index"] == index]
        statement = _statement(record, actions, topics)
        statements.append(statement)
        citations = [item for item in detail.get("evidence", []) if not item.get("review")]
        citations = sorted(citations, key=lambda citation: citation["claim"] not in claims)[:2]
        for item in citations:
            ref = {"mandate_id": record["mandate_id"], **item}
            references.append(ref)
            if detail.get("cloud_allowed") and not has_embedded_secret(item["quote"]):
                contexts.append({"id": len(references), "statement": statement, **ref})
    answer = "\n".join(statements) if statements else "El lote no aporta información suficiente para esa consulta. Prueba con un mandato, una alerta o un tema concreto."
    warnings = []
    actual = "local"
    if mode != "local" and allow_external and contexts:
        try:
            session = GeminiSession(GeminiSettings.load(), on_success=on_gemini_success)
            try:
                synthesis = session.answer(question, contexts[:8])
            finally:
                session.close()
            if has_embedded_secret(synthesis.answer):
                raise GeminiError("response", "La respuesta requiere revisión antes de mostrarla.")
            answer = synthesis.answer
            references = [references[index - 1] for index in dict.fromkeys(synthesis.citations)]
            actual = "gemini"
            warnings.append("Síntesis asistida. Contrasta las referencias con el texto original.")
        except GeminiError as exc:
            warnings.append(str(exc))
    elif mode != "local":
        warnings.append("La consulta externa necesita autorización y fragmentos elegibles. Se usó la consulta local.")
    return {"answer": answer, "mode": actual, "references": references, "warnings": warnings}
