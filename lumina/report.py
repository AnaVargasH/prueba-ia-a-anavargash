"""Generación de los artefactos del contrato de la Pista A."""

from collections import Counter
import html
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .profile import Profile


ALERTS = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
STATUS = {"yes": "Aplica", "partial": "Aplica en parte", "pending": "Por confirmar", "no": "Fuera de alcance"}


def report_order(result: dict) -> tuple:
    days = result["days_to_effective"]
    return ALERTS.index(result["alert_level"]), days is None, days or 0, result["mandate_id"].casefold()


def _cell(value: str) -> str:
    # Un título de entrada no puede quedar como HTML ni convertirse en vínculo Markdown.
    text = html.escape(" ".join(str(value).split()), quote=False)
    return re.sub(r"([\\|\[\]`*_#])", r"\\\1", text)


def _executive_summary(results: list[dict], profile: Profile) -> str:
    counts = Counter(result["alert_level"] for result in results)
    heading = f"# Resumen ejecutivo{(' · ' + _cell(profile.company)) if profile.company else ''}"
    lines = [heading, "", f"Fecha de referencia **{profile.reference_date.isoformat()}**. "
             f"Se analizaron **{len(results)}** documentos.", "",
             " · ".join(f"**{counts[alert]} {alert}**" for alert in ALERTS), "",
             "| Alerta | Mandato | Alcance | Fecha | Siguiente paso |",
             "| --- | --- | --- | --- | --- |"]
    for result in results:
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
    lines.extend(["", "## Lectura por mandato", ""])
    for result in results:
        uncertainties = []
        if result["discrepancies"]:
            uncertainties.append("Hay una discrepancia para verificar.")
        if result["penalty"]["stated"]:
            uncertainties.append("El archivo indica un importe de penalización. Ver la cláusula en el JSON.")
        actions = result["recommended_actions"]
        second = f" {_cell(actions[1])}" if result["alert_level"] == "CRITICAL" and len(actions) > 1 else ""
        lines.append(f"- **{_cell(result['mandate_id'])}**. {_cell(result['applies_reason'])} "
                     f"{_cell(result['alert_reason'])}{second} {' '.join(uncertainties)}".rstrip())
    lines.extend(["", "El detalle y las citas están en `mandatos.json`.", ""])
    return "\n".join(lines)


def write_reports(results: list[dict], profile: Profile, output_path: Path) -> None:
    output_path.mkdir(parents=True, exist_ok=True)
    contents = {
        "mandatos.json": json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        "resumen.md": _executive_summary(results, profile),
    }
    staged = {}
    try:
        for name, content in contents.items():
            with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=output_path,
                                    delete=False, prefix=".lumina-") as temp:
                staged[name] = Path(temp.name)
                temp.write(content)
        for name, temp in staged.items():
            temp.replace(output_path / name)
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
