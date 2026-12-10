"""Prueba de una carga EML con el tipo MIME enviado por el navegador."""

from email import policy
from email.parser import BytesParser
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from web import Handler


class WebUploadTests(unittest.TestCase):
    def test_browser_mime_for_eml_is_analyzed(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        notice = (examples / "mandatos_nuevos" / "02_aviso_correo.eml").read_bytes()
        request = (
            b'Content-Type: multipart/form-data; boundary="web-boundary"\r\n\r\n'
            b'--web-boundary\r\n'
            b'Content-Disposition: form-data; name="documents"; filename="aviso.eml"\r\n'
            b'Content-Type: message/rfc822\r\n\r\n' + notice + b'\r\n--web-boundary--\r\n'
        )
        config = SimpleNamespace(profile=examples / "perfil_demostracion.json")
        handler = SimpleNamespace(server=SimpleNamespace(config=config))
        with TemporaryDirectory() as folder:
            payload = Handler.analyze(handler, BytesParser(policy=policy.default).parsebytes(request), Path(folder))
        self.assertEqual(payload["records"][0]["mandate_id"], "DEMO-NEW-02")
        self.assertEqual(payload["records"][0]["alert_level"], "HIGH")
