"""Generate a Word report for executive review from one analysis."""

from collections import defaultdict
from io import BytesIO
from textwrap import shorten
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from .actions import AREAS, build_actions, detail_at, evidence_refs
from .export_style import (
    ALERT_FILLS, BACKGROUND, BORDER, CARD, DATASET, INK, MODE, PALE_PRIMARY, PALE_TEAL,
    PRIMARY, SECONDARY, STATUS, TEAL, metrics, question_lines, shown, source_label, xml_text,
)


_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_P = "http://schemas.openxmlformats.org/package/2006/relationships"
_OPEN = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_WIDTH = 10120
_URGENT = ("CRITICAL", "HIGH")
_TOP_LIMIT = 6


def _run(value) -> str:
    return f'<w:r><w:t xml:space="preserve">{escape(xml_text(str(value)))}</w:t></w:r>'


def _p(value="", style="Normal") -> str:
    content = "<w:r><w:br/></w:r>".join(_run(line) for line in str(value).splitlines() or [""])
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>{content}</w:p>'


def _td(content: str, width: int, color: str) -> str:
    return (
        f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>'
        f'<w:shd w:val="clear" w:fill="{color}"/><w:vAlign w:val="top"/></w:tcPr>{content}</w:tc>'
    )


def _table_parts(widths, rows) -> str:
    grid = "".join(f'<w:gridCol w:w="{width}"/>' for width in widths)
    borders = "".join(f'<w:{edge} w:val="single" w:sz="4" w:color="{BORDER}"/>'
                      for edge in ("top", "left", "bottom", "right", "insideH", "insideV"))
    margin = "".join(f'<w:{edge} w:w="100" w:type="dxa"/>' for edge in ("top", "left", "bottom", "right"))
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
        f'<w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/>'
        f'<w:tblCellMar>{margin}</w:tblCellMar></w:tblPr>'
        f'<w:tblGrid>{grid}</w:tblGrid>{"".join(rows)}</w:tbl>'
    )


def _table(headers, rows, widths, *, highlight_column=None) -> str:
    header = "".join(_td(_p(text, "TableHeading"), width, PALE_PRIMARY) for text, width in zip(headers, widths))
    body = [f"<w:tr><w:trPr><w:tblHeader/></w:trPr>{header}</w:tr>"]
    for index, row in enumerate(rows):
        cells = []
        for column, (text, width) in enumerate(zip(row, widths)):
            shade = CARD if index % 2 == 0 else BACKGROUND
            if column == highlight_column:
                shade = ALERT_FILLS.get(str(text).split("\n")[0], shade)
            cells.append(_td(_p(text, "TableCell"), width, shade))
        body.append(f'<w:tr><w:trPr><w:cantSplit/></w:trPr>{"".join(cells)}</w:tr>')
    return _table_parts(widths, body)


def _cards(counts: dict) -> str:
    widths = (3370, 3370, 3380)
    items = list(counts.items())
    rows = []
    for index in range(0, len(items), 3):
        cells = []
        for col, (label, value) in enumerate(items[index:index + 3]):
            fill = PALE_TEAL if col == 2 else PALE_PRIMARY
            cells.append(_td(_p(label, "MetricLabel") + _p(value, "MetricValue"), widths[col], fill))
        rows.append(f'<w:tr><w:trPr><w:cantSplit/></w:trPr>{"".join(cells)}</w:tr>')
    return _table_parts(widths, rows)


def _date(record: dict) -> str:
    date = record.get("effective_date")
    days = record.get("days_to_effective")
    if date is None:
        return "Vigencia por confirmar"
    return f"{date} ({days:+d} días)" if type(days) is int else date


def _ref(record: dict) -> str:
    return "\n".join(filter(None, [record.get("mandate_id"), record.get("title")])) or "Mandato sin referencia"


def _obligation(record: dict, detail: dict) -> str:
    if detail.get("summary"):
        return detail["summary"]
    if description := next((item for item in record.get("recommended_actions", [])
                            if item.startswith(("El mandato pide", "El aviso recomienda"))), None):
        return description
    if record.get("applies_to_company") in ("yes", "partial") and record.get("is_mandated"):
        return "Revisar la obligación para el alcance aplicable en la cita del anexo."
    return record.get("applies_reason") or "Alcance y obligación por confirmar."


def _group(actions) -> dict:
    groups = defaultdict(list)
    for action in actions:
        groups[action.get("owner") or "Área por definir"].append(action)
    return groups


def _executive(records: list[dict], actions: list[dict], metadata: dict, details) -> list[str]:
    counts, alerts, _, _ = metrics(records)
    mode = metadata.get("mode")
    dataset = DATASET.get(metadata.get("dataset"), "Por confirmar")
    company = metadata.get("company")
    header = "Acquiring & Schemes" + (f" · {company}" if company else "")
    body = [
        _p("Informe ejecutivo de mandatos", "Title"),
        _p(header, "Subtitle"),
        _p(f"Fecha de referencia  {shown(metadata.get('reference_date'))}     ·     Modo utilizado  {MODE.get(mode, shown(mode))}", "Meta"),
        _p(f"Origen del lote  {shown(metadata.get('source'))}     ·     Datos  {dataset}", "Meta"),
        _p("Resumen ejecutivo", "Heading1"),
        _p(
            f"El lote presenta {counts['Mandatos analizados']} mandatos. "
            f"La priorización concentra {alerts['CRITICAL']} alertas críticas y {alerts['HIGH']} altas. "
            f"Hay {counts['Alcance por confirmar']} mandatos cuyo alcance requiere confirmación."
        ),
        _cards(counts),
        _p("Mandatos críticos y altos", "Heading1"),
    ]
    ranked = sorted(
        ((index, record) for index, record in enumerate(records) if record.get("alert_level") in _URGENT),
        key=lambda pair: (_URGENT.index(pair[1]["alert_level"]), pair[1].get("days_to_effective") or 0),
    )
    if ranked:
        owners = defaultdict(list)
        for action in actions:
            owners[action.get("record_index")].append(action.get("owner"))
        rows = [
            (_ref(record), f"{record['alert_level']}\n{_date(record)}",
             shorten(_obligation(record, detail_at(details, index)), width=260, placeholder="…"),
             ", ".join(dict.fromkeys(value for value in owners[index] if value)) or "Área por definir")
            for index, record in ranked[:_TOP_LIMIT]
        ]
        body.append(_table(("Mandato", "Alerta y vigencia", "Obligación o acción", "Áreas propuestas"),
                           rows, (2130, 1740, 4180, 2070), highlight_column=1))
        if len(ranked) > _TOP_LIMIT:
            body.append(_p(f"{len(ranked) - _TOP_LIMIT} mandatos adicionales figuran en el anexo.", "Meta"))
    else:
        body.append(_p("El lote no registra alertas críticas ni altas."))
    body.append(_p("Riesgos y seguimiento", "Heading1"))
    for label, key, note in (
        ("Contradicciones", "Mandatos con contradicciones", "Confirmar con Schemes la regla y vigencia aplicables."),
        ("Importes documentados", "Penalizaciones documentadas", "Validar la exposición económica y sus condiciones."),
        ("Datos pendientes", "Preguntas abiertas", "Canalizar las preguntas a las áreas propuestas en el anexo."),
    ):
        if counts[key]:
            body.append(_p(f"{label} · {counts[key]}. {note}"))
    if not any(counts[k] for k in ("Mandatos con contradicciones", "Penalizaciones documentadas", "Preguntas abiertas")):
        body.append(_p("No se registraron contradicciones, importes documentados ni preguntas abiertas en el lote."))
    grouped = _group(actions)
    if grouped:
        body.append(_p("Plan de acción por área", "Heading1"))
        entries = [
            (area, len(values), shorten(values[0]["action"], width=150, placeholder="…"))
            for area, values in grouped.items()
        ]
        body.append(_table(("Área principal propuesta", "Acciones", "Primer paso propuesto"), entries, (2700, 980, 6440)))
    body.extend((
        _p("Limitaciones del análisis", "Heading1"),
        _p("La lectura se basa en los archivos y el perfil de este lote. Las áreas son propuestas de coordinación. "
           "Las obligaciones, excepciones e importes que afecten una decisión requieren validación con la cláusula y edición vigentes."),
    ))
    if warnings := metadata.get("warnings", []):
        body.extend(_p(warning, "Meta") for warning in warnings)
    return body


def _mandates_annex(records, details) -> list[str]:
    if not records:
        return []
    result = [_p("Anexo · Mandatos y evidencia", "Annex")]
    for index, record in enumerate(records):
        detail = detail_at(details, index)
        status = record.get("applies_to_company")
        title = " · ".join(filter(None, [record.get("mandate_id"), record.get("title")]))
        brand = record.get("brand") or "Marca por confirmar"
        result.extend((
            _p(title or "Mandato sin referencia", "Heading2"),
            _p(f"{brand}  ·  {shown(record.get('alert_level'))}  ·  {STATUS.get(status, shown(status))}  ·  {_date(record)}", "Meta"),
            _p(_obligation(record, detail)),
        ))
        if detail.get("file"):
            result.append(_p(f"Fuente · {detail['file']}", "Meta"))
        if penalty := record.get("penalty", {}).get("text"):
            result.append(_p(f"Penalización documentada · {penalty}"))
        for discrepancy in record.get("discrepancies", []):
            result.append(_p(f"Contradicción · {discrepancy}"))
        if questions := record.get("open_questions", []):
            result.append(_p("Preguntas abiertas", "SmallHeading"))
            result.append(_p(question_lines(questions), "Meta"))
        evidence = evidence_refs(record, detail, include_supplemental=True)
        useful = ("Síntesis Gemini", "required_action", "optional_action", "effective_date", "penalty", "is_mandated",
                  "countries_in_footprint", "systems_impacted", "audience")
        selected = [item for claim in useful for item in evidence if item["claim"] == claim]
        if selected:
            result.append(_p("Citas de apoyo", "SmallHeading"))
            rows = []
            for item in selected[:5]:
                location = source_label(item)
                if item["review"]:
                    location = f"{location} · Revisión sugerida" if location else "Revisión sugerida"
                rows.append((item["claim"], item["quote"], location))
            result.append(_table(("Campo", "Cita textual", "Localización"), rows, (1880, 5480, 2760)))
        result.extend(_p(warning, "Meta") for warning in detail.get("warnings", []))
    return result


def _actions_annex(actions) -> list[str]:
    if not actions:
        return []
    groups = _group(actions)
    order = list(AREAS) + [area for area in groups if area not in AREAS]
    result = [_p("Anexo · Acciones por área", "Annex")]
    for area in order:
        if rows := groups.get(area):
            result.append(_p(area, "Heading2"))
            lines = [
                (shown(row.get("mandate_id")),
                 "\n".join(filter(None, (row.get("priority"), row.get("date")))),
                 "\n".join(filter(None, (row.get("action"), row.get("reason")))),
                 ", ".join(row.get("support", [])))
                for row in rows
            ]
            result.append(_table(("Mandato", "Prioridad y vigencia", "Acción y justificación", "Apoyo propuesto"),
                                 lines, (1850, 1460, 4870, 1940), highlight_column=1))
    return result


def _font(size, color, *, bold=False):
    weight = "<w:b/>" if bold else ""
    return f'<w:rFonts w:ascii="Segoe UI" w:hAnsi="Segoe UI"/>{weight}<w:color w:val="{color}"/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'


def _style(style, size, color=INK, *, bold=False, before=0, after=0, line=275, keep=False, page=False, outline=None):
    flags = ("<w:keepNext/><w:keepLines/>" if keep else "") + ("<w:pageBreakBefore/>" if page else "")
    outline_xml = f'<w:outlineLvl w:val="{outline}"/>' if outline is not None else ""
    spacing = f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>'
    base = '<w:basedOn w:val="Normal"/>' if style != "Normal" else ""
    default = ' w:default="1"' if style == "Normal" else ""
    return (
        f'<w:style w:type="paragraph" w:styleId="{style}"{default}><w:name w:val="{style}"/>{base}'
        f'<w:pPr>{flags}{spacing}{outline_xml}</w:pPr><w:rPr>{_font(size, color, bold=bold)}</w:rPr></w:style>'
    )


def _styles() -> str:
    styles = (
        _style("Normal", 22, after=125),
        _style("Title", 58, INK, bold=True, after=140, line=250, keep=True),
        _style("Subtitle", 29, TEAL, bold=True, after=175, line=250, keep=True),
        _style("Heading1", 32, INK, bold=True, before=265, after=100, line=250, keep=True, outline=0),
        _style("Heading2", 25, TEAL, bold=True, before=190, after=70, line=245, keep=True, outline=1),
        _style("SmallHeading", 21, TEAL, bold=True, before=80, after=45, line=245, keep=True),
        _style("Annex", 40, INK, bold=True, after=190, line=250, keep=True, page=True, outline=0),
        _style("Meta", 19, SECONDARY, after=100, line=250),
        _style("MetricLabel", 18, SECONDARY, bold=True, after=35, line=235, keep=True),
        _style("MetricValue", 43, INK, bold=True, line=240),
        _style("TableHeading", 20, INK, bold=True, line=235),
        _style("TableCell", 19, INK, line=244),
        _style("Header", 20, PRIMARY, bold=True, line=240),
        _style("Footer", 18, SECONDARY, line=240),
    )
    return f'<w:styles xmlns:w="{_W}"><w:docDefaults><w:rPrDefault><w:rPr><w:lang w:val="es"/></w:rPr></w:rPrDefault></w:docDefaults>{"".join(styles)}</w:styles>'


def _page_band(tag, style, label, *, final=False):
    side = "top" if final else "bottom"
    accent = BORDER if final else PRIMARY
    fields = (
        f'{_run("  ·  Página ")}<w:fldSimple w:instr="PAGE">{_run("1")}</w:fldSimple>'
        if final else ""
    )
    return (
        f'<w:{tag} xmlns:w="{_W}"><w:p><w:pPr><w:pStyle w:val="{style}"/>'
        f'<w:pBdr><w:{side} w:val="single" w:sz="8" w:space="7" w:color="{accent}"/></w:pBdr></w:pPr>'
        f'{_run(label)}{fields}</w:p></w:{tag}>'
    )


def export_docx(
    records: list[dict], actions: list[dict] | None = None, metadata: dict | None = None, *,
    details: list[dict] | None = None,
) -> bytes:
    """Return a Word package with a concise executive view and review annexes."""
    if actions is None:
        actions = build_actions(records, details)
    body = _executive(records, actions, metadata or {}, details)
    body.extend(_mandates_annex(records, details))
    body.extend(_actions_annex(actions))
    section = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId2"/><w:footerReference w:type="default" r:id="rId3"/>'
        '<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1190" w:right="1060" w:bottom="1090" w:left="1060" '
        'w:header="475" w:footer="485" w:gutter="0"/></w:sectPr>'
    )
    document = f'<w:document xmlns:w="{_W}" xmlns:r="{_R}"><w:body>{"".join(body)}{section}</w:body></w:document>'
    content_types = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        '</Types>'
    )
    relations = "".join(
        f'<Relationship Id="rId{index}" Type="{_R}/{kind}" Target="{part}"/>'
        for index, (kind, part) in enumerate((("styles", "styles.xml"), ("header", "header1.xml"), ("footer", "footer1.xml")), 1)
    )
    parts = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": f'<Relationships xmlns="{_P}"><Relationship Id="rId1" Type="{_R}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{_P}">{relations}</Relationships>',
        "word/document.xml": document,
        "word/styles.xml": _styles(),
        "word/header1.xml": _page_band("hdr", "Header", "Lumina Mandate Intelligence"),
        "word/footer1.xml": _page_band("ftr", "Footer", "Acquiring & Schemes", final=True),
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for path, content in parts.items():
            archive.writestr(path, _OPEN + content)
    return buffer.getvalue()
