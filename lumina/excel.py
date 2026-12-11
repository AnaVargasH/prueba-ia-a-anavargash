"""Export an executive summary and inspectable data tables in XLSX format."""

from datetime import date
from io import BytesIO
from textwrap import wrap

from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .actions import build_actions, detail_at, evidence_refs
from .export_style import (
    ALERT_COLORS, ALERT_FILLS, BACKGROUND, BORDER, CARD, DATASET, INK, MODE, PALE_PRIMARY,
    PALE_TEAL, PRIMARY, SECONDARY, STATUS, TEAL, date_cell, metrics, question_lines,
    shown, source_label, xml_text,
)


_MANDATES = (
    ("ID del mandato", 23), ("Marca", 17), ("Título", 43), ("Alerta", 15),
    ("Vigencia", 16), ("Días a vigencia", 17), ("Obligatorio", 15), ("Aplicabilidad", 19),
    ("Países en operación", 22), ("Audiencia", 27), ("Sistemas impactados", 29),
    ("Penalización documentada", 25), ("Texto de penalización", 46), ("Motivo de alerta", 48),
    ("Motivo de aplicabilidad", 50), ("Resumen de análisis", 58), ("Archivo fuente", 34),
)
_ALERTS = (
    ("ID del mandato", 23), ("Marca", 17), ("Título", 43), ("Alerta", 15),
    ("Vigencia", 16), ("Días a vigencia", 17), ("Aplicabilidad", 18),
    ("Motivo de alerta", 50), ("Archivo fuente", 34),
)
_ACTIONS = (
    ("ID del mandato", 23), ("Título", 40), ("Acción recomendada", 54),
    ("Área principal propuesta", 26), ("Áreas de apoyo propuestas", 34), ("Prioridad", 16),
    ("Vigencia documentada", 22), ("Justificación", 54), ("Evidencia relacionada", 62),
    ("Información pendiente", 58),
)
_QUESTIONS = (("ID del mandato", 23), ("Área propuesta", 26), ("Pregunta", 68), ("Archivo fuente", 34))
_EVIDENCE = (
    ("ID del mandato", 23), ("Tipo", 19), ("Campo", 25), ("Cita / observación", 73),
    ("Archivo fuente", 34), ("Página", 13), ("Sección", 27), ("Revisión sugerida", 20),
)


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=f"FF{color}")


def _value(cell, value) -> None:
    if isinstance(value, str):
        # XLSX text is safe even if a source intentionally begins with a formula prefix.
        clean = xml_text(value).encode("utf-16-le")[:65534].decode("utf-16-le", errors="ignore")
        cell.value = clean
        cell.data_type = "s"
    else:
        cell.value = value
    if isinstance(value, date):
        cell.number_format = "yyyy-mm-dd"


def _text_style(cell, *, size=11, bold=False, color=INK, fill=None) -> None:
    cell.font = Font(name="Segoe UI", size=size, bold=bold, color=f"FF{color}")
    cell.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    if fill:
        cell.fill = _fill(fill)


def _band(sheet, row, left, right, value, *, end_row=None, **style):
    sheet.merge_cells(start_row=row, start_column=left, end_row=end_row or row, end_column=right)
    cell = sheet.cell(row, left)
    _value(cell, value)
    _text_style(cell, **style)


def _configure(sheet, title, subtitle, columns, accent=PRIMARY) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.tabColor = f"FF{accent}"
    for number, width in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    _band(sheet, 1, 1, len(columns), title, end_row=2, size=24, bold=True, fill=PALE_PRIMARY)
    _band(sheet, 3, 1, len(columns), subtitle, size=10, color=SECONDARY, fill=BACKGROUND)
    sheet.row_dimensions[1].height = 25
    sheet.row_dimensions[2].height = 16
    sheet.row_dimensions[3].height = 24
    sheet.row_dimensions[4].height = 9


def _data_table(
    workbook, title, subtitle, columns, rows, *, table_name, priority=None, freeze="B6",
) -> None:
    sheet = workbook.create_sheet(title)
    _configure(sheet, title, subtitle, [width for _, width in columns])
    sheet.freeze_panes = freeze
    for index, (header, _) in enumerate(columns, 1):
        cell = sheet.cell(5, index)
        _value(cell, header)
        _text_style(cell, bold=True, fill=PALE_PRIMARY)
    sheet.row_dimensions[5].height = 31
    row_line = Side(style="thin", color=f"FF{BORDER}")
    row_number = 5
    for row_number, values in enumerate(rows, 6):
        height = 25
        for index, ((_, width), value) in enumerate(zip(columns, values), 1):
            cell = sheet.cell(row_number, index)
            _value(cell, value)
            _text_style(cell, size=10, fill=BACKGROUND if row_number % 2 else CARD)
            cell.border = Border(bottom=row_line)
            if isinstance(value, str):
                lines = sum(max(1, len(wrap(line, width=max(4, int(width * 0.91) - 2)))) for line in value.split("\n"))
                height = max(height, min(405, 12 + lines * 15))
        sheet.row_dimensions[row_number].height = height
    last = get_column_letter(len(columns))
    if row_number > 5:
        table = Table(displayName=table_name, ref=f"A5:{last}{row_number}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False, showColumnStripes=False)
        sheet.add_table(table)
    else:
        sheet.auto_filter.ref = f"A5:{last}5"
        _band(sheet, 7, 1, len(columns), "Sin registros en esta vista.", color=SECONDARY)
    if priority and row_number > 5:
        for level, color in ALERT_FILLS.items():
            rule = CellIsRule(operator="equal", formula=[f'"{level}"'], fill=_fill(color))
            sheet.conditional_formatting.add(f"{priority}6:{priority}{row_number}", rule)


def _distribution(sheet, column, label, value_label, entries) -> None:
    for index, content in enumerate((label, value_label), column):
        cell = sheet.cell(13, index)
        _value(cell, content)
        _text_style(cell, bold=True, fill=PALE_PRIMARY)
    for row, (key, count) in enumerate(entries, 14):
        for index, content in enumerate((key, count), column):
            cell = sheet.cell(row, index)
            _value(cell, content)
            _text_style(cell, size=10, fill=BACKGROUND if row % 2 else CARD)
        sheet.row_dimensions[row].height = 22


def _summary(workbook, records, metadata) -> None:
    sheet = workbook.active
    sheet.title = "Resumen"
    _configure(sheet, "Lumina Mandate Intelligence", "Resumen ejecutivo · Acquiring & Schemes", [16] * 12)
    sheet.freeze_panes = "A5"
    counts, alerts, brands, scope = metrics(records)
    for index, (label, value) in enumerate(counts.items()):
        start = 1 + (index % 3) * 4
        row = 5 + (index // 3) * 2
        shade = PALE_TEAL if index % 3 == 2 else PALE_PRIMARY
        _band(sheet, row, start, start + 2, label, bold=True, color=SECONDARY, fill=shade)
        _band(sheet, row + 1, start, start + 2, value, size=25, bold=True, fill=shade)
        sheet.row_dimensions[row].height = 23
        sheet.row_dimensions[row + 1].height = 33
    mode = metadata.get("mode")
    dataset = DATASET.get(metadata.get("dataset"), "Por confirmar")
    date_text = shown(metadata.get("reference_date"))
    _band(sheet, 10, 1, 12, f"Empresa · {shown(metadata.get('company'))}     Fecha de referencia · {date_text}", fill=BACKGROUND)
    _band(sheet, 11, 1, 12, f"Origen · {shown(metadata.get('source'))}     Datos · {dataset}     Modo utilizado · {MODE.get(mode, shown(mode))}", fill=BACKGROUND)
    sheet.row_dimensions[10].height = 22
    sheet.row_dimensions[11].height = 22
    _distribution(sheet, 1, "Criticidad", "Mandatos", [(level, alerts[level]) for level in ALERT_COLORS])
    brand_table = sorted(brands.items(), key=lambda pair: (-pair[1], pair[0]))
    _distribution(sheet, 5, "Marca", "Mandatos", brand_table)
    status_table = [(label, scope[key]) for key, label in STATUS.items()]
    if unknown := sum(count for key, count in scope.items() if key not in STATUS):
        status_table.append(("Sin dato", unknown))
    _distribution(sheet, 9, "Aplicabilidad", "Mandatos", status_table)
    sheet.column_dimensions["I"].width = 24
    sheet.row_dimensions[13].height = 24
    chart_row = max(21, 15 + len(brand_table))
    if records:
        bars = BarChart()
        bars.type = "bar"
        bars.title = "Mandatos por criticidad"
        bars.legend = None
        bars.x_axis.scaling.orientation = "maxMin"
        bars.y_axis.title = "Mandatos"
        bars.add_data(Reference(sheet, min_col=2, min_row=13, max_row=18), titles_from_data=True)
        bars.set_categories(Reference(sheet, min_col=1, min_row=14, max_row=18))
        bars.series[0].data_points = [
            DataPoint(idx=index, spPr=GraphicalProperties(solidFill=color))
            for index, color in enumerate(ALERT_COLORS.values())
        ]
        bars.dLbls = DataLabelList(showVal=True)
        bars.width, bars.height = 13.8, 8.2
        sheet.add_chart(bars, f"A{chart_row}")

        ring = DoughnutChart()
        ring.title = "Alcance de los mandatos"
        ring.holeSize = 66
        status_end = 13 + len(status_table)
        ring.add_data(Reference(sheet, min_col=10, min_row=13, max_row=status_end), titles_from_data=True)
        ring.set_categories(Reference(sheet, min_col=9, min_row=14, max_row=status_end))
        ring.series[0].data_points = [
            DataPoint(idx=index, spPr=GraphicalProperties(solidFill=color))
            for index, color in enumerate((TEAL, PRIMARY, "DDB64C", "8496B0", BORDER)[:len(status_table)])
        ]
        ring.width, ring.height = 13.8, 8.2
        sheet.add_chart(ring, f"G{chart_row}")
    else:
        _band(sheet, chart_row, 1, 12, "Sin mandatos para ilustrar en gráficas.", color=SECONDARY)
    note_row = chart_row + (17 if records else 2)
    if warnings := metadata.get("warnings"):
        _band(sheet, note_row, 1, 12, "\n".join(warnings), size=10, color=SECONDARY, fill=BACKGROUND)
        sheet.row_dimensions[note_row].height = min(160, 18 * len(warnings) + 12)


def _mandate_rows(records, details):
    for index, row in enumerate(records):
        detail = detail_at(details, index)
        penalty = row.get("penalty", {})
        yield (
            row.get("mandate_id"), row.get("brand"), row.get("title"), row.get("alert_level"),
            date_cell(row.get("effective_date")), row.get("days_to_effective"), row.get("is_mandated"),
            row.get("applies_to_company"), ", ".join(row.get("countries_in_footprint", [])),
            ", ".join(row.get("audience", [])), "\n".join(row.get("systems_impacted", [])),
            penalty.get("stated"), penalty.get("text"), row.get("alert_reason"), row.get("applies_reason"),
            detail.get("summary"), detail.get("file"),
        )


def _alert_rows(records, details):
    severity = {level: index for index, level in enumerate(ALERT_COLORS)}

    def order(pair):
        index, row = pair
        days = row.get("days_to_effective")
        return severity.get(row.get("alert_level"), len(severity)), days is None, days or 0, index

    for index, row in sorted(enumerate(records), key=order):
        yield (
            row.get("mandate_id"), row.get("brand"), row.get("title"), row.get("alert_level"),
            date_cell(row.get("effective_date")), row.get("days_to_effective"), row.get("applies_to_company"),
            row.get("alert_reason"), detail_at(details, index).get("file"),
        )


def _action_rows(actions):
    for action in actions:
        citations = [
            f"{item['quote']} ({source_label(item)})" if source_label(item) else item["quote"]
            for item in action.get("evidence", [])
        ]
        yield (
            action.get("mandate_id"), action.get("mandate_title"), action.get("action"), action.get("owner"),
            ", ".join(action.get("support", [])), action.get("priority"), date_cell(action.get("date")),
            action.get("reason"), "\n".join(citations), question_lines(action.get("pending", [])),
        )


def _question_rows(records, details):
    for index, record in enumerate(records):
        for question in record.get("open_questions", []):
            yield record.get("mandate_id"), question.get("ask_to"), question.get("question"), detail_at(details, index).get("file")


def _evidence_rows(records, details):
    for index, record in enumerate(records):
        detail = detail_at(details, index)
        for item in evidence_refs(record, detail, include_supplemental=True):
            yield (
                record.get("mandate_id"), "Evidencia", item.get("claim"), item.get("quote"),
                item.get("file"), item.get("page"), item.get("section"), item.get("review"),
            )
        for item in record.get("discrepancies", []):
            yield record.get("mandate_id"), "Contradicción", None, item, detail.get("file"), None, None, True


def export_xlsx(
    records: list[dict], actions: list[dict] | None = None, metadata: dict | None = None, *,
    details: list[dict] | None = None,
) -> bytes:
    """Return Excel bytes for precisely the supplied analysis or filtered selection."""
    workbook = Workbook()
    workbook.properties.title = "Lumina Mandate Intelligence"
    workbook.properties.subject = "Reporte de Acquiring & Schemes"
    _summary(workbook, records, metadata or {})
    if actions is None:
        actions = build_actions(records, details)
    _data_table(workbook, "Mandatos", "Datos del dictamen y trazabilidad por archivo.", _MANDATES,
                _mandate_rows(records, details), table_name="MandatosTabla", priority="D", freeze="C6")
    _data_table(workbook, "Alertas", "Ordenadas de mayor a menor criticidad y por vigencia.", _ALERTS,
                _alert_rows(records, details), table_name="AlertasTabla", priority="D")
    _data_table(workbook, "Plan de acción", "Áreas propuestas para coordinar y validar las acciones.", _ACTIONS,
                _action_rows(actions), table_name="AccionesTabla", priority="F")
    _data_table(workbook, "Preguntas abiertas", "Información que requiere confirmación y área sugerida.", _QUESTIONS,
                _question_rows(records, details), table_name="PreguntasTabla")
    _data_table(workbook, "Evidencias y contradicciones", "Citas textuales, localización y observaciones que requieren revisión.", _EVIDENCE,
                _evidence_rows(records, details), table_name="EvidenciasTabla")
    content = BytesIO()
    workbook.save(content)
    return content.getvalue()
