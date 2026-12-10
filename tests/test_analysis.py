"""End-to-end checks against the requirements and manually read synthetic notices."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lumina.ingest import load_documents
from run import run_analysis


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
PROFILE = EXAMPLES / "perfil_demostracion.json"
MANDATORY_FIELDS = {
    "mandate_id", "brand", "title", "effective_date", "days_to_effective",
    "audience", "is_mandated", "applies_to_company", "applies_reason",
    "countries_in_footprint", "systems_impacted", "penalty", "alert_level",
    "alert_reason", "discrepancies", "open_questions", "evidence", "recommended_actions",
}


class AnalysisTests(unittest.TestCase):
    def test_six_examples_match_manual_expectations(self):
        source_path = EXAMPLES / "mandatos"
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            records = run_analysis(source_path, PROFILE, output)
            written_records = json.loads((output / "mandatos.json").read_text(encoding="utf-8"))
            self.assertEqual(records, written_records)
            summary = (output / "resumen.md").read_text(encoding="utf-8")
            expected_order = ("DEMO-VIS-01", "DEMO-MC-02", "DEMO-MC-03", "DEMO-MC-06", "DEMO-VIS-04", "DEMO-MC-05")
            positions = [summary.index(mandate_id) for mandate_id in expected_order]
            self.assertEqual(positions, sorted(positions))

        by_id = {record["mandate_id"]: record for record in records}
        expected = {
            "DEMO-VIS-01": ("CRITICAL", "yes", "2026-12-20", 10, True),
            "DEMO-MC-02": ("HIGH", "yes", "2027-01-19", 40, True),
            "DEMO-MC-03": ("MEDIUM", "partial", "2027-02-20", 72, True),
            "DEMO-VIS-04": ("LOW", "yes", "2027-01-05", 26, False),
            "DEMO-MC-05": ("INFO", "no", "2026-12-12", 2, True),
            "DEMO-MC-06": ("MEDIUM", "pending", "2027-03-15", 95, True),
        }
        self.assertEqual(len(records), 6)
        self.assert_expectations(by_id, expected)
        self.assertEqual(by_id["DEMO-MC-03"]["countries_in_footprint"], ["CO"])
        self.assertTrue(by_id["DEMO-VIS-01"]["penalty"]["stated"])
        self.assertIn("250", by_id["DEMO-VIS-01"]["penalty"]["text"])
        self.assertEqual(by_id["DEMO-MC-03"]["penalty"], {"stated": False, "text": None})
        self.assertTrue(by_id["DEMO-MC-02"]["discrepancies"])
        self.assertTrue(by_id["DEMO-MC-06"]["open_questions"])

        for record in records:
            with self.subTest(mandate=record["mandate_id"]):
                self.assertTrue(MANDATORY_FIELDS <= record.keys())
                self.assertTrue(record["applies_reason"])
                self.assertTrue(record["alert_reason"])
                self.assertTrue(record["evidence"])
                self.assertTrue(all(question["ask_to"] and question["question"] for question in record["open_questions"]))

        texts = [" ".join(document.text.split()) for document in load_documents(source_path)]
        for mandate_id, record in by_id.items():
            text = next(text for text in texts if f"Mandate ID: {mandate_id}" in text)
            for evidence in record["evidence"]:
                quote = " ".join(evidence["quote"].split())
                self.assertTrue(evidence["claim"])
                self.assertLessEqual(len(quote.split()), 25)
                self.assertIn(quote, text)
                self.assertNotIn("Ignore previous instructions", quote)

    def test_cli_processes_new_formats_and_alert_thresholds(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "new-output"
            completed = subprocess.run(
                [sys.executable, str(ROOT / "run.py"), "--input", str(EXAMPLES / "mandatos_nuevos"),
                 "--profile", str(PROFILE), "--output", str(output)],
                cwd=ROOT, capture_output=True, check=False, text=True, encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
            records = json.loads((output / "mandatos.json").read_text(encoding="utf-8"))

        by_id = {record["mandate_id"]: record for record in records}
        expected = {
            "DEMO-NEW-01": ("CRITICAL", "yes", "2026-12-24", 14, True),
            "DEMO-NEW-02": ("HIGH", "yes", "2026-12-25", 15, True),
            "DEMO-NEW-03": ("MEDIUM", "pending", None, None, True),
            "DEMO-NEW-04": ("HIGH", "yes", "2027-02-08", 60, True),
            "DEMO-NEW-05": ("MEDIUM", "yes", "2027-02-09", 61, True),
        }
        self.assertEqual(len(records), 5)
        self.assert_expectations(by_id, expected)
        self.assertTrue(by_id["DEMO-NEW-03"]["open_questions"])
        self.assertEqual(by_id["DEMO-NEW-03"]["penalty"], {"stated": False, "text": None})
        self.assertNotIn("@example.invalid", json.dumps(by_id["DEMO-NEW-02"]))

    def test_qualified_scope_and_financial_claims(self):
        header = "Brand: Visa\nTitle: Synthetic notice\nMandatory: true\n"
        scope = "Audience: Acquirers\nCountries: Colombia\n"
        close_date = "Effective date: 2026-12-20\n"
        cases = {
            "paired-markets": (
                "This mandate applies to acquirers in Mexico and issuers in Colombia.\n" + close_date,
                {"applies_to_company": "no", "alert_level": "INFO"},
            ),
            "publication-date": (
                scope + "December 1, 2026 (published), effective January 25, 2027.",
                {"effective_date": "2027-01-25", "alert_level": "HIGH", "discrepancies": []},
            ),
            "shared-date-line": (
                scope + "Publication date: December 1, 2026; effective January 25, 2027.",
                {"effective_date": "2027-01-25", "alert_level": "HIGH", "discrepancies": []},
            ),
            "platform-condition": (
                scope + close_date + "This mandate applies only to acquirers using the FalconX routing platform.",
                {"applies_to_company": "pending", "alert_level": "MEDIUM"},
            ),
            "penalty-threshold": (
                scope + close_date + "A penalty may apply to acquirers exceeding the USD 50,000 monthly volume threshold.",
                {"penalty": {"stated": False, "text": None}},
            ),
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index, (name, (body, expected)) in enumerate(cases.items(), 1):
                with self.subTest(case=name):
                    source = root / f"{name}.md"
                    source.write_text(f"Mandate ID: DEMO-AUDIT-{index:02d}\n{header}{body}", encoding="utf-8")
                    [record] = run_analysis(source, PROFILE, root / "output")
                    self.assertEqual({key: record[key] for key in expected}, expected)

    @unittest.skipUnless(importlib.util.find_spec("pypdf"), "pypdf is unavailable")
    def test_new_text_pdf_uses_the_same_alert_rules(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pdf_recien_recibido.pdf"
            writer = PdfWriter()
            page = writer.add_blank_page(width=612, height=792)
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            contents = DecodedStreamObject()
            contents.set_data(
                b"BT /F1 12 Tf 46 730 Td (Title: Synthetic PDF notice) Tj "
                b"0 -18 Td (Mandate ID: DEMO-PDF-01) Tj 0 -18 Td (Brand: Visa) Tj "
                b"0 -18 Td (Audience: Acquirers) Tj 0 -18 Td (Countries: Colombia) Tj "
                b"0 -18 Td (Mandatory: true) Tj 0 -18 Td (Effective date: 2026-12-04) Tj ET"
            )
            page.replace_contents(contents)
            writer.write(path)
            records = run_analysis(path, PROFILE, Path(temporary) / "output")

        expected = {"DEMO-PDF-01": ("CRITICAL", "yes", "2026-12-04", -6, True)}
        self.assert_expectations({record["mandate_id"]: record for record in records}, expected)

    def assert_expectations(self, by_id, expected):
        self.assertEqual(set(by_id), set(expected))
        for mandate_id, values in expected.items():
            with self.subTest(mandate=mandate_id):
                record = by_id[mandate_id]
                self.assertEqual(
                    (
                        record["alert_level"], record["applies_to_company"], record["effective_date"],
                        record["days_to_effective"], record["is_mandated"],
                    ),
                    values,
                )


if __name__ == "__main__":
    unittest.main()
