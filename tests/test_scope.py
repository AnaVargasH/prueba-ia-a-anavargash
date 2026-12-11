"""Verify scope from both the mandate and the brand's declared footprint."""

from pathlib import Path
import unittest

from lumina.analyze import analyze_document
from lumina.ingest import SourceDocument
from lumina.profile import load_profile


PROFILE = Path(__file__).resolve().parents[1] / "examples" / "perfil_demostracion.json"


class BrandFootprintTests(unittest.TestCase):
    def test_target_and_company_coverage_are_both_checked(self):
        profile = load_profile(PROFILE)
        cases = (
            ("Visa", "Colombia", "yes", ["CO"], "CRITICAL"),
            ("Visa", "Colombia and Mexico", "partial", ["CO"], "CRITICAL"),
            ("Visa", "Mexico", "no", [], "INFO"),
            ("Mastercard", "Colombia", "partial", ["CO"], "CRITICAL"),
            ("Visa", "To be confirmed", "pending", [], "MEDIUM"),
            ("Visa", "Worldwide", "yes", ["CO"], "CRITICAL"),
        )
        for brand, targets, status, footprint, alert in cases:
            with self.subTest(brand=brand, targets=targets):
                source = SourceDocument(Path("scope-test.md"), "\n".join((
                    "Mandate ID: DEMO-SCOPE-01",
                    "Title: Synthetic authorization notice",
                    f"Brand: {brand}",
                    "Audience: Acquirers",
                    f"Countries: {targets}",
                    "Mandatory: true",
                    "Effective date: 2026-12-24",
                    "Penalty: USD 750 per violation.",
                )))
                record = analyze_document(source, profile)
                self.assertEqual(record["applies_to_company"], status)
                self.assertEqual(record["countries_in_footprint"], footprint)
                self.assertEqual(record["alert_level"], alert)
                self.assertEqual(record["effective_date"], "2026-12-24")
                self.assertEqual(record["days_to_effective"], 14)
                self.assertTrue(record["is_mandated"])
                self.assertTrue(record["penalty"]["stated"])
                self.assertIn("USD 750", record["penalty"]["text"])
                if targets == "Colombia and Mexico":
                    self.assertIn("MX", record["applies_reason"])
                    self.assertIn({"claim": "countries_in_footprint", "quote": f"Countries: {targets}"}, record["evidence"])
