"""Integración HTTP con un servidor en loopback y sin llamadas a Gemini."""

from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from openpyxl import load_workbook

from lumina.gemini import GeminiSettings
from run import run_analysis
from web import DEMO_INPUT, DEMO_PROFILE, Handler, ReportStore, ThreadingHTTPServer, initial_reports


class QuietHandler(Handler):
    def log_message(self, _format, *args):
        pass


class WebApiTests(unittest.TestCase):
    def test_report_queries_and_filtered_downloads(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        profile = examples / "perfil_demostracion.json"
        with TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
            output = Path(folder) / "reports"
            run_analysis(examples / "mandatos", profile, output, dataset="synthetic")
            server.config = SimpleNamespace(output=output, profile=profile)
            server.reports = ReportStore()
            server_thread = Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            url = f"http://127.0.0.1:{server.server_port}"

            def request(path, payload=None, extra=None):
                data = json.dumps(payload).encode() if payload is not None else None
                headers = {"Content-Type": "application/json", **(extra or {})}
                with urlopen(Request(url + path, data=data, headers=headers), timeout=10) as response:
                    return response.headers, response.read()

            try:
                with patch("web.GeminiSettings.load", return_value=GeminiSettings()):
                    active = json.loads(request("/api/report")[1])["report"]
                    report_id = active["id"]
                    self.assertEqual(len(active["records"]), 6)
                    self.assertEqual(active["metadata"]["dataset"], "synthetic")
                    self.assertEqual(active["metadata"]["mode"], "local")
                    self.assertEqual(json.loads(request("/api/check", {})[1])["connection"], "missing_key")
                    result = json.loads(request("/api/chat", {"report_id": report_id, "question": "¿Qué vigencia tiene DEMO-VIS-01?"})[1])
                    self.assertEqual(result["mode"], "local")
                    self.assertIn("2026-12-20", result["answer"])
                    self.assertTrue(result["references"][0]["file"])
                    for fmt in ("xlsx", "docx", "json", "md"):
                        headers, data = request("/api/export", {"report_id": report_id, "format": fmt, "indices": [0]})
                        self.assertIn("attachment", headers["Content-Disposition"])
                        if fmt == "xlsx":
                            sheet = load_workbook(BytesIO(data), read_only=True)["Mandatos"]
                            values = " ".join(str(cell.value) for row in sheet for cell in row)
                            self.assertIn("DEMO-VIS-01", values)
                            self.assertNotIn("DEMO-MC-02", values)
                        elif fmt == "docx":
                            with ZipFile(BytesIO(data)) as docx:
                                text = docx.read("word/document.xml")
                                self.assertIn(b"DEMO-VIS-01", text)
                                self.assertNotIn(b"DEMO-MC-02", text)
                        elif fmt == "json":
                            self.assertEqual(len(json.loads(data)), 1)
                        else:
                            self.assertIn(b"DEMO-VIS-01", data)
                    with self.assertRaises(HTTPError) as sent:
                        request("/api/export", {"report_id": report_id, "format": "json", "indices": [True]})
                    self.assertEqual(sent.exception.code, 422)
                    sent.exception.close()
                    with self.assertRaises(HTTPError) as crossed:
                        request("/api/report", extra={"Origin": "http://otro-origen.invalid"})
                    self.assertEqual(crossed.exception.code, 403)
                    crossed.exception.close()
            finally:
                server.shutdown()
                server_thread.join(timeout=3)


@contextmanager
def serve_batches(history: Path, profile: Path = DEMO_PROFILE):
    with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
        server.config = SimpleNamespace(profile=profile, history=history)
        server.reports = initial_reports(history)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=3)


def fetch(url, path, *, data=None, media="application/json"):
    with urlopen(Request(url + path, data=data, headers={"Content-Type": media}), timeout=15) as response:
        return json.load(response)


class BatchApiTests(unittest.TestCase):
    def test_gemini_connection_tracks_requests_and_not_saved_or_cached_modes(self):
        boundary = "lumina-gemini-status-test"
        media = f"multipart/form-data; boundary={boundary}"
        quote = "Acquirers in Colombia must register the transaction reference."
        notice = ("Title: Transaction reference registration\nMandate ID: DEMO-STATUS-01\nBrand: Visa\n"
                  "Audience: Acquirers\nCountries: Colombia\nEffective date: 2026-12-24\n" + quote).encode()

        def upload(url, mode):
            fields = ''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
                             for name, value in (("mode", mode), ("allow_external", "true")))
            header = (f'{fields}--{boundary}\r\nContent-Disposition: form-data; name="documents"; '
                      'filename="notice.txt"\r\nContent-Type: text/plain\r\n\r\n')
            payload = header.encode() + notice + f"\r\n--{boundary}--\r\n".encode()
            return fetch(url, "/api/analyze", data=payload, media=media)

        sdk = Mock()
        sdk.models.generate_content.return_value.text = json.dumps({
            "facts": [{"kind": "action", "quote": quote, "page": None}], "summary": "", "summary_quote": "",
        })
        with TemporaryDirectory() as folder:
            history = Path(folder)
            settings = GeminiSettings(key="simulated", cache_dir=history / "cache")
            with patch("web.GeminiSettings.load", return_value=settings), patch("lumina.gemini.genai.Client", return_value=sdk):
                with serve_batches(history) as url:
                    local = upload(url, "local")
                    self.assertEqual(local["metadata"]["mode"], "local")
                    self.assertEqual(local["status"]["connection"], "not_checked")
                    assisted = upload(url, "gemini")
                    self.assertEqual(assisted["metadata"]["mode"], "gemini")
                    self.assertEqual(assisted["status"]["connection"], "connected")
                with serve_batches(history) as url:
                    previous = fetch(url, f"/api/report?batch={assisted['batch_id']}")
                    self.assertEqual(previous["report"]["metadata"]["mode"], "gemini")
                    self.assertEqual(previous["status"]["connection"], "not_checked")
                    cached = upload(url, "gemini")
                    self.assertEqual(cached["metadata"]["cache_hits"], 1)
                    self.assertEqual(cached["status"]["connection"], "not_checked")
                    sdk.models.generate_content.return_value.text = json.dumps({"answer": "Consulta verificada.", "citations": [1]})
                    answer = fetch(url, "/api/chat", data=json.dumps({
                        "report_id": cached["id"], "question": "¿Qué obligación indica DEMO-STATUS-01?",
                        "mode": "gemini", "allow_external": True,
                    }).encode())
                    self.assertEqual(answer["mode"], "gemini")
                    self.assertEqual(answer["status"]["connection"], "connected")
        self.assertEqual(sdk.models.generate_content.call_count, 2)
        sdk.models.get.assert_not_called()

    def test_upload_uses_bundled_profile_or_reports_pending_without_it(self):
        boundary = "lumina-profile-test"
        media = f"multipart/form-data; boundary={boundary}"
        source = DEMO_INPUT.parent / "mandatos_nuevos" / "01_aviso_narrativo.txt"
        header = (f'--{boundary}\r\nContent-Disposition: form-data; name="documents"; filename="{source.name}"\r\n'
                  'Content-Type: text/plain\r\n\r\n').encode()
        payload = header + source.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        with TemporaryDirectory() as folder:
            history = Path(folder)
            (history / "perfil_activo.json").write_text("{}", encoding="utf-8")
            missing = history / "missing.json"
            with serve_batches(history, missing) as url:
                baseline = fetch(url, "/api/analyze", data=payload, media=media)
                self.assertEqual(baseline["records"][0]["days_to_effective"], 14)
            with patch("web.DEMO_PROFILE", missing), serve_batches(history, missing) as url:
                fallback = fetch(url, "/api/analyze", data=payload, media=media)
                restored = fetch(url, f"/api/report?batch={fallback['batch_id']}")["report"]
                record = restored["records"][0]
                self.assertEqual(record["effective_date"], "2026-12-24")
                self.assertIsNone(record["days_to_effective"])
                self.assertEqual(record["applies_to_company"], "pending")
                self.assertIsNone(restored["metadata"]["reference_date"])

    def test_startup_has_demo_and_public_results_without_a_gemini_call(self):
        with TemporaryDirectory() as folder, patch("web.GeminiSettings.load", return_value=GeminiSettings(key="simulated")), \
                patch("web.GeminiSession") as gemini, serve_batches(Path(folder)) as url:
            default = fetch(url, "/api/report")["report"]
            catalog = fetch(url, "/api/batches")
            public = fetch(url, "/api/report?batch=public")["report"]
            new = fetch(url, "/api/report?batch=synthetic-new")["report"]
            gemini.assert_not_called()
        self.assertEqual(catalog["default_batch_id"], "demo")
        self.assertEqual(default["batch_id"], "demo")
        self.assertEqual(len(default["records"]), 6)
        self.assertEqual(default["metadata"]["dataset"], "synthetic")
        self.assertTrue(default["actions"])
        self.assertTrue(default["details"][0]["evidence"])
        self.assertEqual(public["metadata"]["dataset"], "public")
        self.assertGreater(len(public["records"]), 0)
        self.assertEqual(new["metadata"]["dataset"], "synthetic")
        self.assertEqual(len(new["records"]), 5)
        self.assertTrue({"demo", "synthetic-new", "public"} <= {item["id"] for item in catalog["batches"]})

    def test_demo_is_restored_without_replacing_terminal_results(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            terminal = root / "output"
            example = next(DEMO_INPUT.iterdir())
            run_analysis(example, DEMO_PROFILE, terminal, dataset="official")
            actual = (terminal / "mandatos.json").read_bytes()
            with patch("web.ROOT", root), patch("web.GeminiSession") as gemini:
                reports = initial_reports(root / "history")
                gemini.assert_not_called()
            self.assertEqual(reports.select()["batch_id"], "demo")
            self.assertEqual(len(reports.select()["records"]), 6)
            self.assertEqual(reports.select("terminal")["metadata"]["dataset"], "official")
            self.assertEqual((terminal / "mandatos.json").read_bytes(), actual)

    def test_uploads_survive_restart_and_keep_preceding_results(self):
        def upload(url, source):
            boundary = "lumina-persistence"
            payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="dataset"\r\n\r\nsynthetic\r\n'
                       f'--{boundary}\r\nContent-Disposition: form-data; name="documents"; filename="{source.name}"\r\n'
                       'Content-Type: text/plain\r\n\r\n').encode() + source.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            return fetch(url, "/api/analyze", data=payload, media=f"multipart/form-data; boundary={boundary}")

        with TemporaryDirectory() as folder, patch("web.GeminiSettings.load", return_value=GeminiSettings()):
            history = Path(folder)
            files = sorted(DEMO_INPUT.glob("*.md"))
            with serve_batches(history) as url:
                first = upload(url, files[0])
                second = upload(url, files[1])
                self.assertNotEqual(first["batch_id"], second["batch_id"])
            self.assertEqual(len(list(history.glob("run-*.json"))), 2)
            self.assertTrue(all(path.name == "resumen.md" for path in history.rglob("*.md")))
            with serve_batches(history) as url:
                default = fetch(url, "/api/report")["report"]
                self.assertEqual(default["batch_id"], "demo")
                catalog = fetch(url, "/api/batches")
                self.assertTrue({first["batch_id"], second["batch_id"]} <= {item["id"] for item in catalog["batches"]})
                for previous in (first, second):
                    restored = fetch(url, f"/api/report?batch={previous['batch_id']}")["report"]
                    self.assertEqual(restored["records"], previous["records"])
                    self.assertEqual(restored["details"], previous["details"])
                    self.assertEqual(restored["actions"], previous["actions"])
                with self.assertRaises(HTTPError) as invalid:
                    fetch(url, "/api/report?batch=..%2F.env")
                self.assertEqual(invalid.exception.code, 422)
                invalid.exception.close()
