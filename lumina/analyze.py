"""Construye el dictamen y aplica la política de alertas de la Pista A."""

import re

from .evidence import EvidenceIndex
from .facts import (
    Evidence, Passage, compact, date_candidates, first_field, normalized, obligation, passages, penalties,
)
from .ingest import SourceDocument
from .profile import Profile
from .scope import determine_scope
from .security import safe_filename


BRANDS = re.compile(r"\b(?:visa(?:net)?|master[ -]?card)\b", re.I)
IDENTIFIER = re.compile(
    r"\b(?:[A-Z]{2,}(?:[-_][A-Z]{1,})*[-_/]\d{2,}(?:[-_./][A-Z0-9]+)*|"
    r"(?:AN|VBN|VB|MC|MCB|MM|GL|VE|AP|EU|ME|NA|LA)[- ]?\d{3,}(?:[-.][A-Z0-9]+)?)\b"
)
REFERENCE_TITLE = re.compile(r"\b(?:manual|handbook|fact sheet|reference guide|core rules|processing rules|operating regulations)\b", re.I)
TITLE_PREAMBLE = re.compile(
    r"^(?:©|(?:page|pagina|copyright|confidential|confidencial)\b)|"
    r"\b(?:visa public|synthetic demonstration|fictional data|not (?:an? )?official|no es (?:un )?(?:aviso|documento) oficial)\b|"
    r"^(?:(?:independent|internal|synthetic|fictional|sample|demo|independiente)\s+)*"
    r"(?:test fixture|testing fixture|test document|synthetic document|sample document|"
    r"documento (?:sintetico|ficticio|de prueba)|material de prueba|for testing only|solo para pruebas)"
    r"(?:$|\s*(?:[/|:–—-]|\())"
)
TITLE_SECTION = re.compile(r"^\d{1,3}(?:(?:\.\d+)*[.)]|\s*[/|–—])\s+")
TITLE_GENERIC = re.compile(
    r"^(?:(?:visa(?:net)?|master\s*card)\s+)?"
    r"(?:(?:network|implementation|compliance|operational|technical)\s+)?"
    r"(?:bulletin|notice|announcement|mandate|boletin|aviso|anuncio|mandato|"
    r"table of contents|contents|scope(?: and applicability)?|effective date|applicability|"
    r"alcance(?: y aplicabilidad)?|vigencia|apendice|appendix|introduccion|introduction)$"
)
TITLE_BODY = re.compile(r"\b(?:must|shall|applies to|effective on|aplica a|deben|deberan)\b")
ACTION_CLAUSE = re.compile(
    r"\b(?:(?P<mandatory>must|shall|(?:are |is )?required to|deben?|deberan?)|"
    r"(?P<optional>may (?:choose to|opt to)|are encouraged to|se recomienda))\s+(?P<action>[^.!?;]+)"
)
ACTION_VERBS = {
    "incorporar": r"add|include|introduce|incluir|incorporar",
    "generar": r"generate|produce|create|generar|crear",
    "reportar": r"submit|send|report|provide|enviar|reportar|presentar",
    "publicar": r"publish|publicar",
    "registrar": r"record|collect|register|registrar|recopilar",
    "conservar": r"retain|keep|archive|store|conservar|mantener|almacenar",
    "validar": r"validate|verify|confirm|check|validar|verificar|confirmar",
    "implementar": r"implement|deploy|adopt|enable|implementar|habilitar|adoptar",
    "actualizar": r"upgrade|update|migrate|actualizar|migrar",
    "probar": r"test|certify|probar|certificar",
}
ACTION_TOPICS = {
    "campos y referencias": r"field|reference|campo|referencia",
    "autorización de pagos": r"authori[sz]ation|autorizacion(?:es)?",
    "archivos y reportes": r"exports?|reports?|files?|exportacion|archivos?|informes?",
    "disputas y contracargos": r"disputes?|chargebacks?|disputas?|contracargos?",
    "conciliación": r"reconciliation|conciliacion",
    "monitoreo de fraude": r"fraud monitoring|fraud detection|monitoreo de fraude",
    "consentimiento": r"consent|consentimiento",
    "registros de eventos": r"event records?|event logs?|registros? de eventos?",
    "terminales": r"terminals?|terminales?",
    "autenticación": r"authentication|autenticacion|3[- ]?d[- ]?secure",
    "liquidación": r"settlement|liquidacion",
    "comercios": r"merchants?|comercios?",
    "seguridad": r"security|encryption|seguridad|cifrado",
    "pasarelas": r"gateways?|pasarelas?",
    "costos y comisiones": r"fees?|costs?|tarifas?|costos?|comisiones?",
}


def _brands_in(text: str) -> set[str]:
    return {"Visa" if match[0].lower().startswith("visa") else "Mastercard" for match in BRANDS.finditer(text)}


def _title_candidate(item: Passage) -> str | None:
    title = (item.value or item.text).strip(" *#`")
    key = normalized(title)
    if not title or key in {"unknown", "not stated", "tbd", "n/a", "por confirmar"} or TITLE_PREAMBLE.search(key):
        return None
    if item.kind == "title" and item.value:
        return title
    if item.kind or not 5 <= len(title) <= 150 or len(title.split()) < 2:
        return None
    if title.endswith((".", ";", ":", "?")) or TITLE_SECTION.match(key) or TITLE_BODY.search(key):
        return None
    return title


def _find_title(items: list[Passage], identifier: str | None) -> tuple[str | None, Passage | None]:
    titles = [item for item in items if item.kind == "title" and item.value]
    for item in titles:
        if title := _title_candidate(item):
            return title, item

    # Use the early document header and prefer substantive lines adjacent to its metadata.
    header = items[:18]
    metadata_start = next((index for index, item in enumerate(header)
                           if item.kind in {"id", "brand", "published"} and item.value), None)
    candidates = []
    fallback = None
    for index, item in enumerate(header):
        if not (title := _title_candidate(item)) or title == identifier:
            continue
        heading = normalized(IDENTIFIER.sub("", title).strip(" /|:-–—"))
        if TITLE_GENERIC.fullmatch(heading) or BRANDS.fullmatch(heading):
            # A brand bulletin with an ID can still identify a notice lacking a separate title.
            if fallback is None and IDENTIFIER.search(title) and _brands_in(title):
                fallback = (title, item)
            continue
        candidates.append((index, title, item))
    if metadata_start is not None:
        leading = [(title, item) for index, title, item in candidates if index < metadata_start]
        if leading:
            return leading[-1]
    if candidates:
        _, title, item = candidates[0]
        return title, item
    return fallback or (None, None)


def get_identity(items: list[Passage], evidence: Evidence) -> tuple[str | None, str | None, str | None]:
    stated_id = first_field(items, "id")
    identifier = None
    identifier_passage = None
    if stated_id:
        match = IDENTIFIER.search(stated_id.value)
        value = (match[0] if match else stated_id.value).strip(" #*`")
        if re.fullmatch(r"[\w][\w .:/-]{0,55}", value) and any(char.isdigit() for char in value):
            identifier = value
            identifier_passage = stated_id
    else:
        for item in items[:8]:
            match = IDENTIFIER.search(item.text)
            if match:
                identifier = match[0]
                identifier_passage = item
                break

    title, title_passage = _find_title(items, identifier)
    brand: str | None = None
    stated_brand = first_field(items, "brand")
    for possible_sources in ([stated_brand], [title_passage], [stated_id], items[:5], items):
        found = [(name, item) for item in possible_sources if item for name in _brands_in(item.value or item.text)]
        if found:
            if len({name for name, _ in found}) == 1:
                brand, item = found[0]
                evidence.add("brand", item.text, brand)
            else:
                for name, item in found[:4]:
                    evidence.add("brand", item.text, name)
            break
    if identifier_passage and identifier:
        evidence.add("mandate_id", identifier_passage.text, identifier)
    if title_passage and title:
        evidence.add("title", title_passage.text, title)
    return identifier, brand, title


def describe_action(items: list[Passage], mandatory: bool, evidence: Evidence) -> str | None:
    for item in items:
        if item.kind not in {"", "required", "scope"}:
            continue
        clause = ACTION_CLAUSE.search(normalized(item.text))
        if not clause or not clause["action"].strip() or bool(clause["mandatory"]) != mandatory:
            continue
        evidence.add("required_action" if mandatory else "optional_action", item.text, clause[0].split()[0])
        detail = clause["action"].strip()
        verb = next((name for name, terms in ACTION_VERBS.items() if re.match(rf"(?:{terms})\b", detail)), None)
        topics = [name for name, terms in ACTION_TOPICS.items() if re.search(rf"\b(?:{terms})\b", detail)]
        if verb and topics:
            subject = " y ".join(topics[:2])
            qualification = "El mandato pide" if mandatory else "El aviso recomienda"
            return f"{qualification} {verb} elementos de {subject}. Revisar la cláusula citada."
        if mandatory:
            return "Revisar el cambio solicitado en la cláusula de obligación citada."
        return "Evaluar la recomendación en la cláusula citada."
    return None


def get_alert(status: str, mandatory: bool, optional: bool, days: int | None) -> tuple[str, str]:
    if status == "no":
        return "INFO", "El mandato está fuera del alcance declarado."
    if status == "pending":
        return "MEDIUM", "Se debe confirmar el alcance antes de escalar por vencimiento."
    if not mandatory and not optional:
        return "MEDIUM", "Se debe confirmar el carácter obligatorio u opcional."
    if not mandatory:
        return "LOW", "El texto presenta el cambio como opcional o recomendado."
    if days is None:
        return "MEDIUM", "Aplica un requisito obligatorio y falta confirmar la fecha."
    prefix = "En los roles o mercados coincidentes, " if status == "partial" else ""
    if days < 0:
        return "CRITICAL", f"{prefix}la obligación está vigente desde hace {-days} días.".capitalize()
    if days == 0:
        return "CRITICAL", f"{prefix}la obligación entra en vigor en la fecha de referencia.".capitalize()
    if days <= 14:
        return "CRITICAL", f"{prefix}la obligación entra en vigor en {days} días.".capitalize()
    if days <= 60:
        return "HIGH", f"{prefix}la obligación entra en vigor en {days} días.".capitalize()
    return "MEDIUM", f"{prefix}la obligación entra en vigor en {days} días.".capitalize()


def recommended_actions(status: str, alert: str, questions: list[dict], systems: list[str]) -> list[str]:
    if status == "no":
        return ["Registrar el dictamen y reevaluarlo si cambia la operación o el alcance."]
    actions = []
    if status == "pending":
        actions.append("Pedir a Schemes que confirme el alcance con la versión vigente del documento.")
    elif alert in {"CRITICAL", "HIGH"}:
        actions.append("Asignar responsable y revisar el plan de cumplimiento para el alcance coincidente.")
    elif alert == "LOW":
        actions.append("Evaluar el beneficio de adoptar la recomendación y registrar la decisión.")
    else:
        actions.append("Revisar el mandato con Schemes y registrar las fechas e hitos confirmados.")
    if systems:
        actions.append("Validar con Tecnología qué cambios y pruebas requieren los sistemas citados.")
    if any(item["ask_to"] == "Finanzas-Pricing" for item in questions):
        actions.append("Consultar a Finanzas-Pricing la exposición económica y su fundamento documental.")
    return actions


def analyze_document(
    source: SourceDocument, profile: Profile, *, semantic_passages: tuple[Passage, ...] = (),
) -> dict:
    items, attempted_instruction = passages(source.text)
    evidence_index = EvidenceIndex(source)
    evidence = Evidence(evidence_index)
    mandate_id, brand, title = get_identity(items, evidence)
    # Native fields precede literal, validated semantic hints.
    seen = set(items)
    for item in semantic_passages:
        if item in seen or not evidence_index.locate(item.text):
            continue
        _, hint_is_untrusted = passages(item.text)
        if not hint_is_untrusted:
            items.append(item)
            seen.add(item)
    source_questions = []
    if source.unreadable_pages:
        pages = ", ".join(map(str, source.unreadable_pages[:12]))
        if len(source.unreadable_pages) > 12:
            pages += ", entre otras"
        source_questions.append({
            "question": f"¿Puedes obtener una versión con texto legible de las páginas {pages} del PDF?",
            "ask_to": "Tecnología",
        })
    if attempted_instruction:
        source_questions.append({
            "question": "¿El documento proviene del canal oficial? Se detectaron instrucciones dirigidas a la herramienta o material sensible excluido.",
            "ask_to": "SecOps",
        })
    fallback_id = safe_filename(source.path.stem)
    if not mandate_id and title and REFERENCE_TITLE.search(title):
        return {
            "mandate_id": fallback_id, "brand": brand, "title": title,
            "effective_date": None, "days_to_effective": None, "audience": [], "is_mandated": False,
            "applies_to_company": "pending",
            "applies_reason": "La fuente es un documento de referencia. El alcance se debe contrastar por cambio o cláusula.",
            "countries_in_footprint": [], "systems_impacted": [], "penalty": {"stated": False, "text": None},
            "alert_level": "MEDIUM",
            "alert_reason": "Hace falta identificar un cambio individual para calcular la vigencia y priorizarlo.",
            "discrepancies": [],
            "open_questions": source_questions + [
                {"question": "¿Qué sección, regla o boletín individual se requiere evaluar?", "ask_to": "Schemes"}
            ],
            "evidence": evidence.items,
            "recommended_actions": ["Seleccionar la sección que describe el cambio y revisar su vigencia y alcance."],
        }
    scope = determine_scope(items, brand, profile, evidence)
    if source.unreadable_pages:
        scope.status = "pending"
        scope.reason = "Quedan páginas del PDF por revisar. El dictamen se limita al texto extraíble."
    questions = scope.questions + source_questions
    discrepancies = []

    def ask(question: str, owner: str = "Schemes") -> None:
        questions.append({"question": question, "ask_to": owner})

    if not mandate_id:
        ask("¿Cuál es el identificador oficial del mandato? Se usa el nombre del archivo como referencia provisional.")
    if not title:
        ask("¿Cuál es el título oficial del mandato?")
    if not brand and not any("marca" in item["question"] for item in questions):
        ask("¿Qué marca emite el mandato?")

    dates, ambiguous = date_candidates(items)
    date_order = sorted(dates)
    effective = date_order[0] if date_order else None
    days = (effective - profile.reference_date).days if effective and profile.reference_date else None
    for value in date_order:
        text, anchor = dates[value]
        evidence.add("effective_date", text, anchor)
    if len(date_order) > 1:
        discrepancies.append("Fechas de vigencia o cumplimiento distintas: " + ", ".join(map(str, date_order))
                             + f". Para priorizar se usa la más temprana ({effective}).")
        ask("¿Cuál fecha corresponde al alcance de la empresa y cuál versión del documento prevalece?")
    if ambiguous:
        for text, anchor in ambiguous[:4]:
            evidence.add("effective_date", text, anchor)
        ask("¿Qué fecha ISO corresponde a la fecha numérica ambigua o inválida del documento?")
    if not effective:
        ask("¿Cuál es la fecha exacta de entrada en vigor o de cumplimiento?")

    mandatory, optional = obligation(items)
    if mandatory:
        evidence.add("is_mandated", mandatory.text)
    if optional:
        evidence.add("is_mandated", optional.text)
    if mandatory and optional:
        discrepancies.append("El texto contiene señales de obligatoriedad y de recomendación. Requiere revisión de la cláusula aplicable.")
        ask("¿Qué cláusula es obligatoria y qué parte es solo recomendación?")
        if scope.status not in {"no", "pending"}:
            scope.status = "pending"
            scope.reason = "Coincide el alcance operativo y se requiere aclarar la obligación aplicable."
    elif not mandatory and not optional:
        ask("¿El cambio es obligatorio o corresponde a una recomendación?")

    amounts, mention = penalties(items)
    seen_amounts: dict[str, str] = {}
    for text, amount in amounts[:8]:
        # Se conserva la cláusula citada, que puede indicar periodicidad o tope.
        quoted = evidence.add("penalty", text, amount)
        if quoted and amount.casefold() in quoted.casefold():
            seen_amounts.setdefault(amount, quoted)
    penalty_text = " | ".join(dict.fromkeys(seen_amounts.values())) or None
    if not seen_amounts:
        if mention:
            evidence.add("penalty", mention.text)
        ask("¿Existe una penalización monetaria y cuál es el importe documentado?", "Finanzas-Pricing")
    if not scope.systems and scope.status != "no":
        ask("¿Qué sistemas, interfaces o procesos necesitan revisión?", "Tecnología")
    alert, alert_reason = get_alert(scope.status, bool(mandatory), bool(optional), days)
    actions = recommended_actions(scope.status, alert, questions, scope.systems)
    action = describe_action(items, bool(mandatory), evidence)
    if action and scope.status in {"yes", "partial"} and (mandatory or optional):
        if alert == "CRITICAL":
            actions.insert(1, action)
        else:
            actions.insert(0, action)
    return {
        "mandate_id": mandate_id or fallback_id,
        "brand": brand,
        "title": compact(title) if title else None,
        "effective_date": effective.isoformat() if effective else None,
        "days_to_effective": days,
        "audience": scope.audience,
        "is_mandated": bool(mandatory),
        "applies_to_company": scope.status,
        "applies_reason": scope.reason,
        "countries_in_footprint": scope.countries,
        "systems_impacted": scope.systems,
        "penalty": {"stated": bool(seen_amounts), "text": penalty_text},
        "alert_level": alert,
        "alert_reason": alert_reason,
        "discrepancies": discrepancies,
        "open_questions": questions,
        "evidence": evidence.items,
        "recommended_actions": actions,
    }
