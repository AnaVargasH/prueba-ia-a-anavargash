"""Generación de los artefactos del contrato de la Pista A."""

from collections import Counter
import html
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

ALERTS = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
STATUS = {"yes": "Aplica", "partial": "Aplica en parte", "pending": "Por confirmar", "no": "Fuera de alcance"}


def report_order(result: dict) -> tuple:
    days = result["days_to_effective"]
    return ALERTS.index(result["alert_level"]), days is None, days or 0, result["mandate_id"].casefold()


def _cell(value: str) -> str:
    # Un título de entrada no puede quedar como HTML ni convertirse en vínculo Markdown.
    text = html.escape(" ".join(str(value).split()), quote=False)
    return re.sub(r"([\\|\[\]`*_#])", r"\\\1", text)


def executive_summary(results: list[dict], metadata: dict, details: list[dict] | None = None) -> str:
    counts = Counter(result["alert_level"] for result in results)
    company = metadata.get("company")
    heading = f"# Resumen ejecutivo{(' · ' + _cell(company)) if company else ''}"
    data_labels = {"synthetic": "sintético de demostración", "public": "fuentes públicas", "official": "declarado como oficial"}
    mode_labels = {"local": "local", "gemini": "Gemini con validación local", "mixed": "mixto"}
    dataset = data_labels.get(metadata.get("dataset"), "origen sin clasificar")
    mode = mode_labels.get(metadata.get("mode"), "por confirmar")
    reference = _cell(metadata.get("reference_date") or "por confirmar")
    lines = [heading, "", f"Fecha de referencia **{reference}**. "
             f"**{len(results)}** mandatos · Lote {dataset} · Procesamiento {mode}.", "",
             " · ".join(f"**{counts[alert]} {alert}**" for alert in ALERTS), "",
             "| Alerta | Mandato | Alcance | Fecha | Siguiente paso |",
             "| --- | --- | --- | --- | --- |"]
    for result in results[:10]:
        title = result["title"] or "Título por confirmar"
        name = _cell(f"{result['mandate_id']} · {title}")
        markets = ", ".join(result["countries_in_footprint"])
        scope = STATUS[result["applies_to_company"]] + (f" ({markets})" if markets else "")
        date = result["effective_date"] or "Por confirmar"
        days = result["days_to_effective"]
        if days is not None:
            date += f" ({days:+d} días)"
        action = _cell(result["recommended_actions"][0])
        lines.append(f"| {result['alert_level']} | {name} | {_cell(scope)} | {date} | {action} |")
    if len(results) > 10:
        lines.extend(["", f"El JSON conserva los {len(results)} mandatos del lote."])
    lines.extend(["", "## Prioridades y puntos de revisión", ""])
    for index, result in enumerate(results[:6]):
        uncertainties = []
        if result["discrepancies"]:
            uncertainties.append("Hay una discrepancia para verificar.")
        if result["penalty"]["stated"]:
            uncertainties.append("El archivo indica un importe de penalización. Ver la cláusula en el JSON.")
        detail = details[index] if details and index < len(details) else {}
        summary = detail.get("summary") or result["alert_reason"]
        if detail.get("mode") in {"gemini", "mixed"}:
            uncertainties.append("Síntesis asistida, revisar su cita.")
        lines.append(f"- **{_cell(result['mandate_id'])}**. {_cell(summary)} {' '.join(uncertainties)}".rstrip())
    if metadata.get("warnings"):
        lines.extend(["", *[f"- {_cell(warning)}" for warning in metadata["warnings"][:4]]])
    lines.extend(["", "Dictámenes en `mandatos.json`. Citas con localizador y responsables propuestos en `analisis.json`.", ""])
    return "\n".join(lines)


def write_reports(results: list[dict], output_path: Path, sidecar: dict, *, exports: bool = False) -> None:
    output_path.mkdir(parents=True, exist_ok=True)
    details, metadata, actions = sidecar["details"], sidecar["metadata"], sidecar["actions"]
    contents = {
        "mandatos.json": (json.dumps(results, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        "resumen.md": executive_summary(results, metadata, details).encode("utf-8"),
        "analisis.json": (json.dumps(sidecar, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    if exports:
        from .excel import export_xlsx
        from .word import export_docx

        contents["mandatos.xlsx"] = export_xlsx(results, actions, metadata, details=details)
        contents["informe_ejecutivo.docx"] = export_docx(results, actions, metadata, details=details)
    staged = {}
    try:
        for name, content in contents.items():
            with NamedTemporaryFile(mode="wb", dir=output_path, delete=False, prefix=".lumina-") as temp:
                staged[name] = Path(temp.name)
                temp.write(content)
        for name, temp in staged.items():
            temp.replace(output_path / name)
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
