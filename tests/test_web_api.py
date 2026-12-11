"""Integración HTTP con un servidor en loopback y sin llamadas a Gemini."""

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
from web import Handler, ReportStore, ThreadingHTTPServer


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
