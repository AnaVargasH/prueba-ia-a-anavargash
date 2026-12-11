"""Integración HTTP con un servidor en loopback y sin llamadas a Gemini."""

from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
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
    def test_configured_profile_is_used_and_persists(self):
        boundary = "lumina-profile-test"
        media = f"multipart/form-data; boundary={boundary}"

        def upload(url, endpoint, field, name, data):
            header = (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                      'Content-Type: application/octet-stream\r\n\r\n').encode()
            return fetch(url, endpoint, data=header + data + f"\r\n--{boundary}--\r\n".encode(), media=media)

        source = DEMO_INPUT.parent / "mandatos_nuevos" / "01_aviso_narrativo.txt"
        profile = json.loads(DEMO_PROFILE.read_text(encoding="utf-8"))
        profile["reference_date"] = "2026-12-19"
        with TemporaryDirectory() as folder:
            history = Path(folder)
            with serve_batches(history) as url:
                initial = fetch(url, "/api/profile")
                self.assertEqual(initial["source"], "default")
                self.assertTrue(initial["valid"])
                baseline = upload(url, "/api/analyze", "documents", source.name, source.read_bytes())
                self.assertEqual(baseline["records"][0]["days_to_effective"], 14)
                updated = upload(url, "/api/profile", "profile", "empresa.json", json.dumps(profile).encode())
                self.assertEqual(updated["source"], "custom")
                with self.assertRaises(HTTPError) as invalid:
                    upload(url, "/api/profile", "profile", "invalido.json", b"{}")
                self.assertEqual(invalid.exception.code, 422)
                invalid.exception.close()
            with serve_batches(history) as url:
                restored = fetch(url, "/api/report")["profile"]
                self.assertEqual(restored["reference_date"], "2026-12-19")
                result = upload(url, "/api/analyze", "documents", source.name, source.read_bytes())
                self.assertEqual(result["records"][0]["days_to_effective"], 5)
                reset = fetch(url, "/api/profile", data=b'{"reset":true}')
                self.assertEqual(reset["source"], "default")
            with serve_batches(history, history / "missing.json") as url:
                self.assertFalse(fetch(url, "/api/profile")["valid"])
                with self.assertRaises(HTTPError) as missing:
                    upload(url, "/api/analyze", "documents", source.name, source.read_bytes())
                self.assertIn("Configuración", json.load(missing.exception)["error"])
                missing.exception.close()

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
