"""Document identity comes from the source heading and its literal evidence."""

from pathlib import Path
import unittest

from lumina.analyze import analyze_document, get_identity
from lumina.facts import Evidence, Passage, passages
from lumina.ingest import SourceDocument, SourcePage
from lumina.profile import load_profile


class IdentityTests(unittest.TestCase):
    def identity(self, content):
        items, _ = passages(content)
        evidence = Evidence()
        return get_identity(items, evidence), evidence.items

    def test_uses_subject_before_metadata_instead_of_banners_and_section_numbers(self):
        result, evidence = self.identity(
            "QUALITY ASSURANCE MATERIAL\n"
            "INTERNAL TEST FIXTURE\n"
            "SYNTHETIC DOCUMENT / NOT AN OFFICIAL VISA NOTICE\n"
            "01 / IMPLEMENTATION NOTICE\n"
            "Daily clearing exception files\n"
            "Mandate ID: MOCK-OPS-574\n"
            "Brand: Mastercard\n"
            "Audience: Acquirers\n"
            "Acquirers must retain the records.\n"
        )
        self.assertEqual(result, ("MOCK-OPS-574", "Mastercard", "Daily clearing exception files"))
        self.assertEqual([item for item in evidence if item["claim"] == "title"],
                         [{"claim": "title", "quote": "Daily clearing exception files"}])

    def test_prefers_explicit_subject_and_preserves_masthead_fallback(self):
        result, _ = self.identity(
            "Visa Bulletin MOCK-PAY-582\n"
            "Earlier background heading\n"
            "Subject: Settlement report cutoffs\n"
            "Brand: Visa\n"
        )
        self.assertEqual(result, ("MOCK-PAY-582", "Visa", "Settlement report cutoffs"))
        fallback, _ = self.identity(
            "Visa Bulletin MOCK-PAY-583\n"
            "Acquirers must implement the procedure.\n"
        )
        self.assertEqual(fallback, ("MOCK-PAY-583", "Visa", "Visa Bulletin MOCK-PAY-583"))

    def test_keeps_title_unknown_when_the_header_only_contains_labels(self):
        result, evidence = self.identity(
            "INDEPENDENT TEST FIXTURE\n"
            "SYNTHETIC DOCUMENT / NOT AN OFFICIAL VISA NOTICE\n"
            "02 / DEPLOYMENT APPENDIX\n"
            "Title: TBD\n"
            "Mandate ID: MOCK-PAY-584\n"
            "Brand: Visa\n"
            "Scope and applicability\n"
            "Acquirers must implement the procedure.\n"
        )
        self.assertEqual(result, ("MOCK-PAY-584", "Visa", None))
        self.assertTrue(all(item["claim"] != "title" for item in evidence))

    def test_does_not_promote_a_semantic_passage_to_document_title(self):
        clause = "Acquirers must file the operational report."
        text = "Brand: Visa\nMandate ID: MOCK-OPS-585\nCountries: Colombia\nAudience: Acquirers\n" + clause
        source = SourceDocument(Path("scope-synthetic.pdf"), text, (SourcePage(1, text),))
        profile = load_profile(Path("examples/perfil_demostracion.json"))
        record = analyze_document(source, profile, semantic_passages=(Passage(clause, "title", "Operational report"),))
        self.assertIsNone(record["title"])
        self.assertFalse(any(item["claim"] == "title" for item in record["evidence"]))


if __name__ == "__main__":
    unittest.main()
