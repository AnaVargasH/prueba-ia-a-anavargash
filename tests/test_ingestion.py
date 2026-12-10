"""Regression tests for new files and explicit profile scope."""

import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from lumina.ingest import IngestError, SourceDocument, load_documents
from lumina.profile import BrandScope, ProfileError, load_profile


class IngestionTests(unittest.TestCase):
    def test_new_files_recursive_and_sorted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "nuevo").mkdir()
            (root / "perfil_empresa.json").write_text("{}", encoding="utf-8")
            (root / "nuevo" / "B.md").write_bytes("Título B\r\nAlcance".encode("utf-16"))
            (root / "A.TXT").write_bytes("Título A".encode("cp1252"))

            self.assertEqual(
                load_documents(root),
                [SourceDocument(root / "A.TXT", "Título A"), SourceDocument(root / "nuevo" / "B.md", "Título B\nAlcance")],
            )

    def test_batch_names_unreadable_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "nuevo.md").write_text("Example text", encoding="utf-8")
            (root / "vacio.txt").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(IngestError, "vacio.txt"):
                load_documents(root)

    def test_docx_paragraphs_and_email_body(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docx_path = root / "nuevo.docx"
            word_xml = (
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>First line</w:t><w:br/>'
                '<w:t>Second line</w:t></w:r></w:p></w:body></w:document>'
            )
            with ZipFile(docx_path, "w") as document:
                document.writestr("word/document.xml", word_xml)
            eml_path = root / "nuevo.eml"
            eml_path.write_text("Subject: New test notice\n\nThis is a test notice.", encoding="utf-8")

            documents = {document.path.suffix: document.text for document in load_documents(root)}
            self.assertEqual(documents[".docx"], "First line\nSecond line")
            self.assertEqual(documents[".eml"], "Subject: New test notice\n\nThis is a test notice.")

    @unittest.skipUnless(importlib.util.find_spec("pypdf"), "pypdf is unavailable")
    def test_pdf_without_text_requests_ocr(self):
        from pypdf import PdfWriter

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sin_texto.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=300)
            writer.write(path)
            with self.assertRaisesRegex(IngestError, "OCR"):
                load_documents(path)


class ProfileTests(unittest.TestCase):
    def test_scope_by_brand_and_empty_values_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "perfil.json"
            path.write_text(
                json.dumps({
                    "fechaReferencia": "2026-12-10",
                    "empresa": {"nombre": "Perfil de prueba", "alcance": {"países": []}},
                    "marcas": {
                        "Visa": {"rol": "acquirer", "países": [{"iso2": "CO"}]},
                        "Mastercard": {"activo": False},
                    },
                }),
                encoding="utf-8-sig",
            )

            profile = load_profile(path)
            self.assertEqual(profile.reference_date, date(2026, 12, 10))
            self.assertEqual(profile.company, "Perfil de prueba")
            self.assertEqual(profile.brands, ("Visa",))
            self.assertEqual(profile.countries, ())
            self.assertIsNone(profile.roles)
            self.assertIsNone(profile.systems)
            self.assertEqual(profile.brand_scopes, (BrandScope("Visa", ("acquirer",), ("CO",)),))

    def test_reference_date_is_required_and_validated(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "perfil.json"
            for data in ({}, {"reference_date": "2026-W49-4"}, {"reference_date": "2026-02-30"}):
                with self.subTest(data=data):
                    path.write_text(json.dumps(data), encoding="utf-8")
                    with self.assertRaises(ProfileError):
                        load_profile(path)


if __name__ == "__main__":
    unittest.main()
