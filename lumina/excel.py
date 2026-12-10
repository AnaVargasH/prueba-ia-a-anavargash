"""Write the analysis as an Excel workbook using only the standard library."""

from io import BytesIO
import json
import re
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


COLUMNS = (
    ("mandate_id", "ID del mandato"),
    ("brand", "Marca"),
    ("title", "Título"),
    ("alert_level", "Alerta"),
    ("alert_reason", "Motivo de alerta"),
    ("effective_date", "Vigencia"),
    ("days_to_effective", "Días para vigencia"),
    ("audience", "Audiencia"),
    ("is_mandated", "Obligatorio"),
    ("applies_to_company", "Aplica a la empresa"),
    ("applies_reason", "Motivo de aplicabilidad"),
    ("countries_in_footprint", "Países en operación"),
    ("systems_impacted", "Sistemas impactados"),
    ("penalty", "Penalización"),
    ("discrepancies", "Discrepancias"),
    ("open_questions", "Preguntas abiertas"),
    ("evidence", "Evidencia"),
    ("recommended_actions", "Acciones recomendadas"),
)

_XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_OFFICE_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_PACKAGE_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
_INVALID_XML = re.compile(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]")


def _cell(reference, value, *, heading=False):
    if type(value) is int:
        return f'<c r="{reference}" s="2"><v>{value}</v></c>'
    if isinstance(value, bool):
        value = "Sí" if value else "No"
    elif value is None:
        value = ""
    elif not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    value = _INVALID_XML.sub("", value)
    # Excel limits strings to 32767 UTF-16 units. Keep the JSON export unabridged.
    value = value.encode("utf-16-le")[:65534].decode("utf-16-le", errors="ignore")
    style = 1 if heading else 2
    return f'<c r="{reference}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'


def export_xlsx(records: list[dict]) -> bytes:
    """Return an XLSX with one row per mandate and no data-dependent formulas."""
    letters = "ABCDEFGHIJKLMNOPQR"
    header = "".join(_cell(f"{letter}1", heading, heading=True) for letter, (_, heading) in zip(letters, COLUMNS))
    rows = [f'<row r="1" ht="28" customHeight="1">{header}</row>']
    for number, record in enumerate(records, start=2):
        cells = "".join(_cell(f"{letter}{number}", record.get(key)) for letter, (key, _) in zip(letters, COLUMNS))
        rows.append(f'<row r="{number}">{cells}</row>')

    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{_PACKAGE_REL}">'
            f'<Relationship Id="rId1" Type="{_OFFICE_REL}/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{_MAIN}" xmlns:r="{_OFFICE_REL}">'
            '<sheets><sheet name="Mandatos" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{_PACKAGE_REL}">'
            f'<Relationship Id="rId1" Type="{_OFFICE_REL}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{_OFFICE_REL}/styles" Target="styles.xml"/>'
            '</Relationships>'
        ),
        "xl/styles.xml": (
            f'<styleSheet xmlns="{_MAIN}">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FF172E42"/><bgColor indexed="64"/></patternFill></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf>'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>'
        ),
        "xl/worksheets/sheet1.xml": (
            f'<worksheet xmlns="{_MAIN}"><dimension ref="A1:R{len(rows)}"/>'
            '<sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/>'
            '<cols><col min="1" max="2" width="22" customWidth="1"/>'
            '<col min="3" max="5" width="34" customWidth="1"/>'
            '<col min="6" max="10" width="23" customWidth="1"/>'
            '<col min="11" max="18" width="42" customWidth="1"/></cols>'
            f'<sheetData>{"".join(rows)}</sheetData><autoFilter ref="A1:R{len(rows)}"/></worksheet>'
        ),
    }
    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as workbook:
        for name, content in parts.items():
            workbook.writestr(name, _XML_HEADER + content)
    return archive.getvalue()
