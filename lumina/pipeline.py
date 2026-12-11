"""Orquesta extracción, validación de hechos y priorización determinista."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from .actions import build_actions
from .analyze import analyze_document
from .evidence import EvidenceIndex
from .facts import EFFECTIVE, ISSUED, NON_REQUIRED, PENALTY, REQUIRED, Passage, compact, passages
from .gemini import MODES, ExtractionResult, GeminiError, GeminiSession, GeminiSettings
from .ingest import SourceDocument, load_documents
from .profile import Profile, load_profile
from .report import report_order
from .schema import records_digest, validate_records
from .scope import SCOPE_CUE, country_codes, role_names
from .security import has_embedded_secret, is_sensitive_source, safe_filename, untrusted_document


DATASETS = ("unspecified", "synthetic", "public", "official")


@dataclass
class Batch:
    records: list[dict]
    details: list[dict]
    metadata: dict
    actions: list[dict]

    def sidecar(self) -> dict:
        return {"metadata": self.metadata, "details": self.details, "actions": self.actions}


def _source_groups(sources: list[SourceDocument]) -> list[list[SourceDocument]]:
    groups = defaultdict(list)
    for source in sources:
        groups[sha256(compact(source.text).encode("utf-8")).digest()].append(source)
    return list(groups.values())


def _semantic_hints(extraction: ExtractionResult, baseline: dict, source: SourceDocument) -> tuple[Passage, ...]:
    """Usa cláusulas literales para campos ausentes; el modelo no emite decisiones."""
    hints = []
    asks_scope = baseline["applies_to_company"] == "pending"
    fragments = [(page.number, page.text) for page in source.pages if page.text] or [(None, source.text)]
    parsed = {page: passages(text)[0] for page, text in fragments}
    for item in extraction.facts:
        quote = compact(item.quote)
        contexts = parsed.get(item.page, []) if item.page is not None else [p for page in parsed.values() for p in page]
        expression = re.compile((r"(?<!\w)" if quote[0].isalnum() else "") + re.escape(quote)
                                + (r"(?!\w)" if quote[-1].isalnum() else ""))
        clause = next((part.text for part in contexts if expression.search(part.text)), "")
        if not clause:
            continue
        kind = None
        if (item.kind == "country" and asks_scope and country_codes(clause, True)
                and not baseline["countries_in_footprint"] and SCOPE_CUE.search(clause.casefold())):
            if not any(word in clause.casefold() for word in ("example", "e.g.", "except", "excluded", "not applicable")):
                kind = "country"
        elif item.kind == "audience" and not baseline["audience"] and role_names(clause) and SCOPE_CUE.search(clause.casefold()):
            kind = "scope"
        elif item.kind == "effective_date" and EFFECTIVE.search(clause) and not ISSUED.search(clause):
            kind = "date"
        elif item.kind == "obligation" and (REQUIRED.search(clause) or NON_REQUIRED.search(clause)):
            kind = ""
        elif item.kind == "penalty" and PENALTY.search(clause):
            kind = "penalty"
        elif item.kind in {"action", "exception"}:
            kind = ""
        if kind is not None:
            hints.append(Passage(clause, kind, clause if kind else ""))
    return tuple(dict.fromkeys(hints))


def _local_summary(record: dict) -> str:
    if record["applies_to_company"] == "no":
        return record["applies_reason"]
    actions = record["recommended_actions"]
    clause = next((item["quote"] for item in record["evidence"] if item["claim"] in {"required_action", "optional_action"}), "")
    description = next((action for action in actions if action.startswith(("El mandato", "El aviso"))), "")
    if description:
        return description
    if clause:
        return f"Cláusula que requiere revisión: «{clause}»"
    return actions[0] if actions else record["applies_reason"]


def _details(group: list[SourceDocument], record: dict, extraction: ExtractionResult, warnings: list[str], sensitive: bool) -> dict:
    source = group[0]
    indexes = [EvidenceIndex(item) for item in group]
    references = []
    missing = 0
    seen = set()

    def reference(claim: str, quote: str, review: bool) -> bool:
        if has_embedded_secret(quote) or not 0 < len(quote.split()) <= 25:
            return False
        locations = [locator for index in indexes for locator in index.locate(quote)]
        for location in locations:
            identity = (claim, quote, *location.values())
            if identity not in seen:
                references.append({"claim": claim, "quote": quote, **location, "review": review})
                seen.add(identity)
        return bool(locations)

    verified = []
    for item in record["evidence"]:
        if reference(item["claim"], item["quote"], False):
            verified.append(item)
        else:
            missing += 1
    if missing:
        record["evidence"] = verified
        record["open_questions"].append({"question": "¿Qué cláusula del original respalda los datos sin cita localizable?", "ask_to": "Schemes"})
        warnings.append(f"{missing} cita(s) sin localizador exacto requieren revisión contra el original.")
    for item in extraction.facts:
        reference(f"Gemini · {item.kind}", compact(item.quote), True)
    summary = _local_summary(record)
    if extraction.summary and not has_embedded_secret(extraction.summary):
        if reference("Síntesis Gemini", compact(extraction.summary_quote), True):
            summary = compact(extraction.summary)
    for item in group:
        if item.unreadable_pages:
            numbers = ", ".join(map(str, item.unreadable_pages[:15]))
            warnings.append(f"{safe_filename(item.path.name)} tiene páginas sin texto extraíble ({numbers}). Requieren OCR o revisión visual.")
    return {
        "mandate_id": record["mandate_id"], "file": safe_filename(source.path.name),
        "sources": [safe_filename(item.path.name) for item in group],
        "pages": len(source.pages) if source.pages else None,
        "unreadable_pages": list(source.unreadable_pages),
        "summary": summary,
        "mode": extraction.mode,
        "evidence": references,
        "warnings": list(dict.fromkeys([*warnings, *extraction.warnings])),
        "cloud_allowed": not sensitive,
    }


def analyze_batch(input_path: Path, profile_path: Path | None, *, skip_paths: tuple[Path, ...] = (),
                  mode: str = "local", allow_external: bool = False, dataset: str = "unspecified",
                  settings: GeminiSettings | None = None, on_gemini_success=None) -> Batch:
    if mode not in MODES or dataset not in DATASETS:
        raise ValueError("Selecciona un modo y un origen de datos admitidos.")
    if mode == "gemini" and not allow_external:
        raise GeminiError("consent", "Autoriza el envío de fragmentos para usar el modo Gemini.")
    profile = load_profile(profile_path) if profile_path is not None else Profile(None, "", None, None, None, None)
    if has_embedded_secret(profile.company):
        raise ValueError("El nombre del perfil contiene una posible credencial. Corrige el archivo antes de continuar.")
    sources = load_documents(input_path, skip_paths=(profile_path, *skip_paths) if profile_path is not None else skip_paths)
    groups = _source_groups(sources)
    notices = []
    if profile_path is None:
        notices.append("Se analizaron los documentos con alcance y fecha de referencia por confirmar.")
    session = None
    configuration = settings
    if mode != "local" and allow_external:
        try:
            configuration = configuration or GeminiSettings.load()
            session = GeminiSession(configuration, on_success=on_gemini_success)
        except GeminiError as exc:
            if mode == "gemini":
                raise
            notices.append(str(exc))
    elif mode == "auto":
        notices.append("Se usó el motor local. El envío a Gemini requiere autorización de la corrida.")

    key = sha256(profile_path.read_bytes()).hexdigest() if session and profile_path is not None else ""
    entries = []
    try:
        for group in groups:
            source = group[0]
            sensitive = any(is_sensitive_source(item) or untrusted_document(item) for item in group)
            warnings = []
            record = analyze_document(source, profile)
            extraction = ExtractionResult()
            if sensitive:
                warnings.append("Se restringió el envío externo debido a una marca de sensibilidad, una posible credencial o instrucciones incrustadas.")
            elif session:
                extraction = session.extract(source, key, allow_fallback=mode == "auto")
                hints = _semantic_hints(extraction, record, source) if extraction.facts else ()
                if hints:
                    record = analyze_document(source, profile, semantic_passages=hints)
            if has_embedded_secret(json.dumps(record, ensure_ascii=False)):
                raise ValueError("Se detectó información con aspecto de credencial en un resultado. Retírala del documento y repite la corrida.")
            entries.append((record, _details(group, record, extraction, warnings, sensitive)))
    finally:
        if session:
            session.close()
    entries.sort(key=lambda pair: report_order(pair[0]))
    records = [record for record, _ in entries]
    validate_records(records, without_reference=profile_path is None)
    details = [detail for _, detail in entries]
    modes = {detail["mode"] for detail in details}
    if any(detail["unreadable_pages"] for detail in details):
        notices.append("El lote incluye PDF con páginas que requieren revisión visual u OCR.")
    if len(groups) < len(sources):
        notices.append(f"Se consolidaron {len(sources) - len(groups)} duplicados de texto y se conservaron sus referencias.")
    metadata = {
        "company": profile.company, "reference_date": profile.reference_date.isoformat() if profile.reference_date else None,
        "mode": next(iter(modes)) if len(modes) == 1 else "mixed", "requested_mode": mode,
        "dataset": dataset, "source": safe_filename(input_path.name), "source_count": len(sources),
        "warnings": notices, "model": configuration.model if configuration and session else None,
        "calls": session.calls if session else 0, "cache_hits": session.cached if session else 0,
        "records_sha256": records_digest(records),
    }
    return Batch(records, details, metadata, build_actions(records, details))
