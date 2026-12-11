"""Propuestas de responsables y seguimiento a partir del análisis documental."""

import re

from .facts import normalized


AREAS = (
    "Schemes", "Tecnología", "Operaciones", "Riesgos", "Finanzas-Pricing",
    "Legal y Compliance", "SecOps", "Comercial", "Dirección",
)

_EXPLICIT = {
    "Schemes": r"schemes|equipo de marca",
    "Tecnología": r"tecnologia|equipo tecnico|engineering",
    "Operaciones": r"operaciones|operations team",
    "Riesgos": r"riesgos|risk team",
    "Finanzas-Pricing": r"finanzas(?:[- ]pricing)?|pricing|finance",
    "Legal y Compliance": r"legal(?: y compliance)?|compliance team|equipo juridico",
    "SecOps": r"secops|security operations",
    "Comercial": r"comercial|sales team",
    "Dirección": r"direccion|executive team",
}
_SIGNALS = {
    "SecOps": r"ciberseguridad|phishing|malware|credenciales|cifrado|encryption|security incidents?|incidentes? de seguridad",
    "Finanzas-Pricing": r"penalizacion(?:es)?|sanciones? monetarias?|exposicion economica|tarifas?|comisiones?|fees?|fines?",
    "Legal y Compliance": r"normativ[ao]s?|regulatori[ao]s?|contractual(?:es)?|privacidad|privacy|regulatory",
    "Riesgos": r"fraude|fraud|umbrales? de riesgo|risk thresholds?|perdidas? esperadas?",
    "Tecnología": r"pasarelas?|gateways?|interfaces?|plataformas?|sistemas?|software|apis?|campos? y referencias|autenticacion|autorizacion|tokenizacion",
    "Operaciones": r"conciliacion|reconciliation|disputas?|contracargos?|disputes?|chargebacks?|terminales?|liquidacion|registros? de eventos|operativos?",
    "Comercial": r"comercios?|merchants?|vinculacion|onboarding|clientes?",
}
_FOCUS = {
    "Schemes": "la interpretación y coordinación del cambio con la marca",
    "Tecnología": "la revisión de sistemas, interfaces y pruebas",
    "Operaciones": "la ejecución y verificación del proceso operativo",
    "Riesgos": "la revisión de exposición y controles de riesgo",
    "Finanzas-Pricing": "la validación de importes, tarifas o exposición económica",
    "Legal y Compliance": "la revisión de condiciones regulatorias, contractuales o de privacidad",
    "SecOps": "la revisión de seguridad y procedencia del documento",
    "Comercial": "la coordinación de cambios que afectan a los comercios",
    "Dirección": "una decisión o escalamiento ejecutivo",
}
_CLAIMS = {
    "Schemes": ("audience", "countries_in_footprint", "effective_date", "is_mandated", "required_action", "optional_action"),
    "Tecnología": ("systems_impacted", "required_action", "optional_action", "effective_date"),
    "Operaciones": ("required_action", "optional_action", "systems_impacted", "countries_in_footprint", "effective_date"),
    "Riesgos": ("required_action", "optional_action", "penalty", "systems_impacted", "effective_date"),
    "Finanzas-Pricing": ("penalty", "required_action", "effective_date"),
    "Legal y Compliance": ("required_action", "is_mandated", "penalty", "audience"),
    "SecOps": ("security", "prompt_injection", "title", "brand"),
    "Comercial": ("audience", "countries_in_footprint", "required_action", "optional_action"),
    "Dirección": ("effective_date", "penalty", "is_mandated", "required_action"),
}


def _has(pattern: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{pattern})\b", text))


def _question_area(label: str | None) -> str | None:
    value = normalized(label or "")
    return next((area for area, pattern in _EXPLICIT.items() if _has(pattern, value)), None)


def _owner(action: str) -> tuple[str, set[str]]:
    value = normalized(action)
    explicit = [area for area, pattern in _EXPLICIT.items() if _has(pattern, value)]
    inferred = [area for area, pattern in _SIGNALS.items() if _has(pattern, value)]
    candidates = explicit + inferred
    return (candidates[0], set(candidates[1:])) if candidates else ("Schemes", set())


def detail_at(details: list[dict] | None, index: int) -> dict:
    return details[index] if details and index < len(details) and details[index] else {}


def evidence_refs(record: dict, detail: dict | None = None, *, include_supplemental: bool = False) -> list[dict]:
    """Keep canonical quotes and enrich their locations from the associated document."""
    detail = detail or {}
    locations: dict[tuple, list[dict]] = {}
    for item in detail.get("evidence", []):
        key = (item.get("claim"), item.get("quote"))
        location = {
            "file": item.get("file") or detail.get("file"),
            "page": item.get("page"),
            "section": item.get("section"),
            "review": bool(item.get("review")),
        }
        entries = locations.setdefault(key, [])
        if location not in entries:
            entries.append(location)
    result = []
    for item in record.get("evidence", []):
        key = (item.get("claim"), item.get("quote"))
        if not key[1]:
            continue
        for info in locations.get(key) or [{"file": detail.get("file"), "page": None, "section": None, "review": False}]:
            entry = {"claim": key[0], "quote": key[1], **info}
            if entry not in result:
                result.append(entry)
    if include_supplemental:
        for (claim, quote), entries in locations.items():
            if quote and claim and (claim.startswith("Gemini · ") or claim == "Síntesis Gemini"):
                result.extend({"claim": claim, "quote": quote, **info} for info in entries if info["review"])
    return result


def _supporting_evidence(evidence: list[dict], owner: str) -> list[dict]:
    ordered = _CLAIMS[owner]
    entries = [item for claim in ordered for item in evidence if item["claim"] == claim]
    # Put one quote per subject first, then add another quote for the same subject if useful.
    first: dict[str, dict] = {}
    for item in entries:
        first.setdefault(item["claim"], item)
    remaining = [item for item in entries if item != first[item["claim"]]]
    return (list(first.values()) + remaining)[:3]


def build_actions(records: list[dict], details: list[dict] | None = None) -> list[dict]:
    """Assign proposed areas without altering the eighteen-field mandate records."""
    result = []
    for index, record in enumerate(records):
        evidence = evidence_refs(record, detail_at(details, index))
        questions = [
            {"question": item["question"], "ask_to": item.get("ask_to")}
            for item in record.get("open_questions", [])
            if item.get("question")
        ]
        proposed = []
        for action in dict.fromkeys(record.get("recommended_actions", [])):
            if action:
                owner, collaborators = _owner(action)
                proposed.append((action, owner, collaborators))
        represented = {owner for _, owner, _ in proposed}
        question_areas = {
            area for item in questions if (area := _question_area(item["ask_to"]))
        }
        if record.get("applies_to_company") == "no":
            question_areas &= {"SecOps"}
        for owner in AREAS:
            if owner in question_areas - represented:
                proposed.append(("Resolver las preguntas abiertas asignadas a esta área.", owner, {"Schemes"}))
        for action, owner, collaborators in proposed:
            alert = record.get("alert_level")
            if alert == "CRITICAL" and owner in {"Schemes", "Tecnología", "Operaciones", "Riesgos"}:
                collaborators.add("Dirección")
            if owner == "Schemes" and record.get("systems_impacted") and record.get("applies_to_company") != "no":
                collaborators.add("Tecnología")
            if owner != "Schemes" and record.get("applies_to_company") in {"partial", "pending"}:
                collaborators.add("Schemes")
            collaborators.discard(owner)
            pending = [item.copy() for item in questions if _question_area(item["ask_to"]) in ({owner} | collaborators)]
            qualification = f"La acción requiere {_FOCUS[owner]}."
            result.append({
                "record_index": index,
                "mandate_id": record.get("mandate_id"),
                "mandate_title": record.get("title"),
                "action": action,
                "owner": owner,
                "support": [area for area in AREAS if area in collaborators],
                "priority": alert,
                "date": record.get("effective_date"),
                "reason": " ".join(filter(None, [qualification, record.get("alert_reason")])),
                "evidence": _supporting_evidence(evidence, owner),
                "pending": pending,
            })
    return result
