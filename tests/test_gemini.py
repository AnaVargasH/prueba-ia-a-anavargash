"""Exercise the Gemini integration with a simulated SDK and local fixtures."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from google.genai.errors import ClientError
import httpx
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from lumina.gemini import GeminiError, GeminiSession, GeminiSettings
from lumina.ingest import SourceDocument, SourcePage, load_documents
from lumina.pipeline import analyze_batch


_OBLIGATION = "Acquirers in Colombia must validate the reconciliation reference."
_SUMMARY = "Los adquirentes de Colombia deben validar la referencia de conciliación."
_DATE = "Effective date: 2026-12-18"
_REQUIRED_FIELDS = set("""
    mandate_id brand title effective_date days_to_effective audience is_mandated
    applies_to_company applies_reason countries_in_footprint systems_impacted penalty
    alert_level alert_reason discrepancies open_questions evidence recommended_actions
""".split())


def _payload(facts=None, *, summary=_SUMMARY, summary_quote=_OBLIGATION):
    if facts is None:
        facts = [{"kind": "action", "quote": _OBLIGATION, "page": 2}]
    return json.dumps({"facts": facts, "summary": summary, "summary_quote": summary_quote})


def _sdk(response=None):
    sdk = Mock()
    sdk.models.generate_content.return_value.text = _payload() if response is None else response
    return sdk


def _source(*pages):
    return SourceDocument(Path("aviso-sintetico.pdf"), "\n\n".join(text for _, text in pages),
                          tuple(SourcePage(number, text) for number, text in pages))


def _test_pdf(path):
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })
    text = [
        "Title: Synthetic reconciliation notice", "Mandate ID: CHECK-PDF-732", "Brand: Visa",
        "Audience: Acquirers", "Countries: Colombia", "Mandatory: true", _DATE, _OBLIGATION,
    ]
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 12 Tf 46 730 Td " + " 0 -18 Td ".join(f"({line}) Tj" for line in text) + " ET").encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


class GeminiTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.settings = GeminiSettings(key="clave-ficticia-de-prueba", retries=0, cache_dir=self.folder / "cache")
        self.source = _source((1, "Table of contents"), (2, _OBLIGATION + "\n" + _DATE))

    def test_missing_key_stops_before_creating_client(self):
        with patch("lumina.gemini.genai.Client") as factory:
            with self.assertRaises(GeminiError) as caught:
                GeminiSession(replace(self.settings, key=""))
        self.assertEqual(caught.exception.code, "missing_key")
        factory.assert_not_called()
        self.assertNotIn(self.settings.key, repr(self.settings))

    def test_connection_check_queries_configured_model_without_a_document(self):
        sdk = _sdk()
        session = GeminiSession(replace(self.settings, model="gemini-modelo-simulado"), sdk=sdk)
        session.check()
        session.close()
        sdk.models.get.assert_called_once_with(model="gemini-modelo-simulado")
        sdk.models.generate_content.assert_not_called()
        sdk.close.assert_called_once()
        self.assertEqual(session.calls, 1)

    def test_structured_result_keeps_only_literal_quotes_in_its_page(self):
        oversized = " ".join(["condición"] * 26)
        source = _source((1, oversized), (2, _OBLIGATION))
        sdk = _sdk(_payload([
            {"kind": "action", "quote": _OBLIGATION, "page": 2},
            {"kind": "action", "quote": _OBLIGATION, "page": 1},
            {"kind": "effective_date", "quote": "Effective date: January 3, 2030.", "page": 2},
            {"kind": "scope", "quote": oversized, "page": 1},
        ], summary_quote="Cita inventada"))
        session = GeminiSession(self.settings, sdk=sdk)
        result = session.extract(source, "perfil-A", allow_fallback=False)
        self.assertEqual([(item.quote, item.page) for item in result.facts], [(_OBLIGATION, 2)])
        self.assertEqual(result.summary, "")
        self.assertTrue(result.warnings)
        self.assertEqual(result.mode, "gemini")
        arguments = sdk.models.generate_content.call_args.kwargs
        document = json.loads(arguments["contents"])
        self.assertEqual([part["page"] for part in document["fragments"]], [1, 2])
        self.assertEqual(arguments["config"].response_mime_type, "application/json")
        config = arguments["config"]
        self.assertIsNone(config.response_schema)
        self.assertEqual(config.response_json_schema["required"], ["facts", "summary", "summary_quote"])
        self.assertNotIn("maxLength", config.response_json_schema["properties"]["summary"])
        self.assertFalse(list(self.settings.cache_dir.glob("*.json")))

    def test_invalid_schema_fails_in_gemini_mode_and_falls_back_in_auto(self):
        sdk = _sdk(_payload([{"kind": "obligation", "quote": _OBLIGATION, "page": "2"}]))
        strict = GeminiSession(self.settings, sdk=sdk)
        with self.assertRaises(GeminiError) as caught:
            strict.extract(self.source, "perfil-A", allow_fallback=False)
        self.assertEqual(caught.exception.code, "response")
        fallback = strict.extract(self.source, "perfil-A", allow_fallback=True)
        self.assertEqual(fallback.mode, "local")
        self.assertFalse(fallback.facts)
        self.assertIn("inválida", fallback.warnings[0])

    def test_rejects_a_completely_unsubstantiated_response(self):
        sdk = _sdk(_payload([{"kind": "action", "quote": "Unsupported statement.", "page": 2}]))
        with self.assertRaises(GeminiError) as caught:
            GeminiSession(self.settings, sdk=sdk).extract(self.source, "perfil-A", allow_fallback=False)
        self.assertEqual(caught.exception.code, "evidence")

    def test_network_retries_and_quota_has_safe_fallback(self):
        sdk = _sdk()
        sdk.models.generate_content.side_effect = [httpx.ConnectError("HOST PRIVADO"), sdk.models.generate_content.return_value]
        with patch("lumina.gemini.sleep") as pause:
            session = GeminiSession(replace(self.settings, retries=1), sdk=sdk)
            result = session.extract(self.source, "perfil-A", allow_fallback=False)
        self.assertEqual((result.mode, session.calls), ("gemini", 2))
        pause.assert_called_once()

        quota_sdk = _sdk()
        quota_sdk.models.generate_content.side_effect = ClientError(429, {"error": {"message": "DETALLE INTERNO"}})
        quota = GeminiSession(self.settings, sdk=quota_sdk)
        fallback = quota.extract(self.source, "perfil-B", allow_fallback=True)
        self.assertEqual(fallback.mode, "local")
        self.assertIn("cuota", fallback.warnings[0])
        self.assertNotIn("DETALLE INTERNO", fallback.warnings[0])

    def test_budget_limits_requests_and_reports_partial_processing(self):
        source = _source((2, _OBLIGATION + "\n" + ("annotation " * 770)),
                         (3, "Second section " + ("annotation " * 770)))
        sdk = _sdk()
        session = GeminiSession(replace(self.settings, max_calls=1), sdk=sdk)
        result = session.extract(source, "perfil-A", allow_fallback=True)
        self.assertEqual((session.calls, result.mode), (1, "mixed"))
        self.assertIn("máximo configurado", result.warnings[-1])

    def test_cache_depends_on_document_profile_model_and_prompt(self):
        def run(settings, source, profile):
            sdk = _sdk()
            session = GeminiSession(settings, sdk=sdk)
            result = session.extract(source, profile, allow_fallback=False)
            self.assertEqual(result.summary, _SUMMARY)
            return session.calls, session.cached

        self.assertEqual(run(self.settings, self.source, "perfil-A"), (1, 0))
        self.assertEqual(run(self.settings, self.source, "perfil-A"), (0, 1))
        self.assertEqual(run(self.settings, self.source, "perfil-B"), (1, 0))
        other_document = _source((1, "Nuevo prólogo del documento"), (2, _OBLIGATION + "\n" + _DATE))
        self.assertEqual(run(self.settings, other_document, "perfil-A"), (1, 0))
        self.assertEqual(run(replace(self.settings, model="gemini-modelo-nuevo"), self.source, "perfil-A"), (1, 0))
        with patch("lumina.gemini.EXTRACT_PROMPT", "Nueva revisión del prompt de extracción."):
            self.assertEqual(run(self.settings, self.source, "perfil-A"), (1, 0))

    def test_real_pdf_page_survives_pipeline_and_json_contract(self):
        profile = self.folder / "perfil.json"
        profile.write_text(json.dumps({
            "company": "Perfil sintético", "reference_date": "2026-12-10",
            "brands": ["Visa"], "roles": ["acquirer"], "countries": ["CO"],
        }), encoding="utf-8")
        pdf = self.folder / "prueba.pdf"
        _test_pdf(pdf)
        source = load_documents(pdf)[0]
        self.assertEqual([page.number for page in source.pages], [1, 2])
        self.assertEqual(source.pages[0].text, "")
        self.assertFalse(source.unreadable_pages)
        sdk = _sdk()
        session = GeminiSession(self.settings, sdk=sdk)
        with patch("lumina.pipeline.GeminiSession", return_value=session):
            batch = analyze_batch(pdf, profile, mode="gemini", allow_external=True,
                                  dataset="synthetic", settings=self.settings)
        self.assertEqual(len(batch.records), 1)
        record = batch.records[0]
        self.assertEqual(set(record), _REQUIRED_FIELDS)
        self.assertEqual((record["effective_date"], record["days_to_effective"], record["alert_level"]),
                         ("2026-12-18", 8, "CRITICAL"))
        self.assertEqual(batch.metadata["mode"], "gemini")
        self.assertEqual(batch.metadata["dataset"], "synthetic")
        self.assertEqual(batch.details[0]["summary"], _SUMMARY)
        self.assertEqual(batch.details[0]["pages"], 2)
        ref = next(item for item in batch.details[0]["evidence"] if item["claim"] == "Síntesis Gemini")
        self.assertEqual((ref["file"], ref["page"], ref["quote"]), ("prueba.pdf", 2, _OBLIGATION))
        sdk.close.assert_called_once()

    def test_chat_accepts_only_references_from_the_retrieved_contexts(self):
        contexts = [{"id": 12, "quote": _OBLIGATION}]
        sdk = _sdk(json.dumps({"answer": _SUMMARY, "citations": [12]}))
        session = GeminiSession(self.settings, sdk=sdk)
        answer = session.answer("¿Qué cambia?", contexts)
        self.assertEqual(answer.citations, [12])
        sdk.models.generate_content.return_value.text = json.dumps({"answer": _SUMMARY, "citations": [99]})
        with self.assertRaises(GeminiError) as caught:
            session.answer("¿Qué cambia?", contexts)
        self.assertEqual(caught.exception.code, "evidence")


if __name__ == "__main__":
    unittest.main()
