"""Verify executive exports and proposed operational assignments."""

from copy import deepcopy
from datetime import datetime
from io import BytesIO
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook

from lumina.actions import build_actions, evidence_refs
from lumina.excel import export_xlsx
from lumina.word import export_docx


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
EXPORT_META = {
    "company": "Lumina Pay · prueba sintética", "reference_date": "2026-12-10",
    "mode": "local", "source": "Vista filtrada",
}


def mandate(**changes):
    return {
        "mandate_id": "EVAL-NEW-701",
        "brand": "Visa",
        "title": "Cambio en el registro de pasarela",
        "effective_date": "2026-12-10",
        "days_to_effective": 0,
        "audience": ["acquirer"],
        "is_mandated": True,
        "applies_to_company": "yes",
        "applies_reason": "Coinciden adquirencia y Colombia.",
        "countries_in_footprint": ["CO"],
        "systems_impacted": ["Gateway"],
        "penalty": {"stated": True, "text": "Fines are USD 100 per file."},
        "alert_level": "CRITICAL",
        "alert_reason": "Vigente en la fecha de referencia.",
        "discrepancies": ["La tabla y el anexo indican fechas diferentes."],
        "open_questions": [
            {"question": "¿Es la copia oficial?", "ask_to": "SecOps"},
            {"question": "¿Qué versión del Gateway se actualiza?", "ask_to": "Tecnología"},
        ],
        "evidence": [
            {"claim": "systems_impacted", "quote": "Systems: Gateway."},
            {"claim": "required_action", "quote": "Acquirers must validate gateway logs."},
            {"claim": "penalty", "quote": "Fines are USD 100 per file."},
        ],
        "recommended_actions": ["Validar los sistemas y los registros de la pasarela."],
        **changes,
    }


def detail():
    return {
        "file": "clausula-prueba.pdf",
        "pages": 12,
        "summary": "Validar los registros de la pasarela para adquirentes.",
        "evidence": [
            {"claim": "systems_impacted", "quote": "Systems: Gateway.", "page": 7, "section": "Alcance"},
            {"claim": "required_action", "quote": "Acquirers must validate gateway logs.", "page": 8, "review": True},
            {"claim": "penalty", "quote": "Monto que no está en el resultado canónico.", "page": 99},
        ],
    }


class ActionsTests(unittest.TestCase):
    def test_responsibilities_follow_the_action_and_keep_canonical_evidence(self):
        records = [mandate()]
        original = deepcopy(records)
        actions = build_actions(records, [detail()])
        self.assertEqual([entry["owner"] for entry in actions], ["Tecnología", "SecOps"])
        self.assertIn("Dirección", actions[0]["support"])
        self.assertEqual(actions[0]["priority"], "CRITICAL")
        self.assertEqual(actions[0]["date"], "2026-12-10")
        self.assertEqual(actions[0]["pending"][0]["ask_to"], "Tecnología")
        self.assertEqual(actions[0]["evidence"][0]["page"], 7)
        self.assertEqual(actions[0]["evidence"][0]["file"], "clausula-prueba.pdf")
        evidence = evidence_refs(records[0], detail())
        self.assertTrue(next(item for item in evidence if item["page"] == 8)["review"])
        self.assertEqual(len(evidence), 3)
        self.assertEqual(records, original)

    def test_missing_or_unrelated_scope_stays_unconfirmed(self):
        record = mandate(
            applies_to_company="no", alert_level="INFO", effective_date=None,
            recommended_actions=["Registrar el dictamen."], evidence=[],
        )
        actions = build_actions([record])
        self.assertEqual([item["owner"] for item in actions], ["Schemes", "SecOps"])
        self.assertTrue(all(item["date"] is None and not item["evidence"] for item in actions))
        self.assertTrue(all("Dirección" not in item["support"] for item in actions))


class ExcelTests(unittest.TestCase):
    def test_workbook_tables_charts_and_source_values(self):
        second = mandate(
            mandate_id="EVAL-NEW-702", effective_date=None, days_to_effective=None,
            title="Por confirmar", alert_level="MEDIUM", applies_to_company="pending",
            penalty={"stated": False, "text": None}, open_questions=[],
            evidence=[], discrepancies=[], recommended_actions=["Consultar a Schemes."],
        )
        payload = export_xlsx([mandate(), second], metadata=EXPORT_META, details=[detail(), {}])
        workbook = load_workbook(BytesIO(payload))
        self.assertEqual(workbook.sheetnames, [
            "Resumen", "Mandatos", "Alertas", "Plan de acción", "Preguntas abiertas", "Evidencias y contradicciones",
        ])
        summary = workbook["Resumen"]
        self.assertEqual((summary["A6"].value, summary["E6"].value, summary["I6"].value), (2, 1, 1))
        self.assertEqual(len(summary._charts), 2)
        for sheet in workbook.worksheets[1:]:
            table = next(iter(sheet.tables.values()))
            self.assertEqual(table.autoFilter.ref, table.ref)
            self.assertIsNotNone(sheet.freeze_panes)
        mandates = workbook["Mandatos"]
        self.assertEqual(mandates["E6"].value, datetime(2026, 12, 10))
        self.assertEqual(mandates["F6"].value, 0)
        self.assertIsNone(mandates["E7"].value)
        self.assertIsNone(mandates["F7"].value)
        self.assertEqual(len(mandates.conditional_formatting), 1)
        evidence = workbook["Evidencias y contradicciones"]
        row = next(cells for cells in evidence.iter_rows(min_row=6, values_only=True) if cells[3] == "Systems: Gateway.")
        self.assertEqual(row[4:7], ("clausula-prueba.pdf", 7, "Alcance"))

    def test_text_cannot_turn_into_formula_or_external_link(self):
        record = mandate(
            title="=1+1", applies_reason="+2+2", brand="@Marca",
            recommended_actions=["-9+1"], discrepancies=["Texto\u0000 de prueba"],
        )
        payload = export_xlsx([record])
        workbook = load_workbook(BytesIO(payload), data_only=False)
        self.assertEqual(workbook["Mandatos"]["C6"].value, "=1+1")
        self.assertEqual(workbook["Mandatos"]["C6"].data_type, "s")
        self.assertEqual(workbook["Mandatos"]["O6"].data_type, "s")
        self.assertEqual(workbook["Plan de acción"]["C6"].data_type, "s")
        with ZipFile(BytesIO(payload)) as package:
            self.assertIsNone(package.testzip())
            self.assertFalse(any("externalLinks" in path for path in package.namelist()))
        empty = load_workbook(BytesIO(export_xlsx([])))
        self.assertEqual(empty["Resumen"]["A6"].value, 0)
        self.assertEqual(len(empty["Resumen"]._charts), 0)
        self.assertEqual(empty["Mandatos"].auto_filter.ref, "A5:Q5")


class WordTests(unittest.TestCase):
    def test_report_has_selected_records_references_and_executive_sections(self):
        record = mandate(title="Revisión <pasarela> & registros")
        package = ZipFile(BytesIO(export_docx([record], metadata=EXPORT_META, details=[detail()])))
        with package:
            self.assertIsNone(package.testzip())
            xml = {path: ElementTree.fromstring(package.read(path)) for path in package.namelist()}
        document = xml["word/document.xml"]
        contents = "\n".join(node.text or "" for node in document.iter(W + "t"))
        self.assertGreaterEqual(len(list(document.iter(W + "tbl"))), 4)
        self.assertIn("Lumina Mandate Intelligence", "".join(xml["word/header1.xml"].itertext()))
        self.assertIsNotNone(xml["word/footer1.xml"].find(f".//{W}fldSimple"))
        for text in (
            "Resumen ejecutivo", "2026-12-10", "CRITICAL", "Revisión <pasarela> & registros",
            "clausula-prueba.pdf · pág. 7 · Alcance", "Visa", "Fines are USD 100 per file.",
            "SecOps", "Limitaciones del análisis",
        ):
            self.assertIn(text, contents)
        self.assertNotIn("EVAL-NEW-702", contents)


if __name__ == "__main__":
    unittest.main()
