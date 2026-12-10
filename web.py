"""Run the local Lumina dashboard on the loopback interface."""

from argparse import ArgumentParser
from base64 import b64encode
from email import policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from lumina.excel import export_xlsx
from lumina.ingest import is_mandate_filename
from run import run_analysis


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_UPLOAD_BYTES = 96 * 1024 * 1024
MAX_PROFILE_BYTES = 1024 * 1024
MAX_FILES = 50
VALID_FILENAME = re.compile(r'^[^<>:"/\\|?*\x00-\x1f]+$')
WINDOWS_DEVICE = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])", re.IGNORECASE)


def report_payload(records: list[dict], summary: str, source: str, files: list[str]) -> dict:
    return {
        "records": records,
        "summary": summary,
        "xlsx": b64encode(export_xlsx(records)).decode("ascii"),
        "source": source,
        "files": files,
    }


def upload_filename(raw_name: str | None) -> str:
    if not raw_name or len(raw_name) > 180 or raw_name.rstrip(" .") != raw_name:
        raise ValueError("Uno de los archivos tiene un nombre vacío, inválido o demasiado largo.")
    if not VALID_FILENAME.fullmatch(raw_name) or WINDOWS_DEVICE.fullmatch(raw_name.split(".", 1)[0].rstrip()):
        raise ValueError("Uno de los archivos tiene un nombre inválido. Renómbralo y vuelve a cargarlo.")
    return raw_name


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, content, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(content)

    def json_reply(self, code, payload):
        content = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.reply(code, content, "application/json; charset=utf-8")

    def is_local(self):
        port = self.server.server_port
        valid_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in valid_hosts or (origin and origin != f"http://{host}"):
            self.json_reply(HTTPStatus.FORBIDDEN, {"error": "Abre el panel en la dirección local mostrada por el servidor."})
            return False
        return True

    def do_GET(self):
        if not self.is_local():
            return
        path = self.path.split("?", 1)[0]
        if path in ASSETS:
            filename, content_type = ASSETS[path]
            self.reply(HTTPStatus.OK, (ROOT / "web" / filename).read_bytes(), content_type)
            return
        if path != "/api/report":
            self.json_reply(HTTPStatus.NOT_FOUND, {"error": "Ruta desconocida."})
            return

        config = self.server.config
        result_path = config.output / "mandatos.json"
        try:
            report = None
            if result_path.is_file():
                records = json.loads(result_path.read_text(encoding="utf-8-sig"))
                if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
                    raise ValueError("mandatos.json debe contener una lista de mandatos.")
                summary_path = config.output / "resumen.md"
                summary = summary_path.read_text(encoding="utf-8-sig") if summary_path.is_file() else ""
                report = report_payload(records, summary, "Salida del programa", [])
            self.json_reply(HTTPStatus.OK, {"report": report, "defaultProfile": config.profile.is_file()})
        except (ValueError, OSError) as exc:
            self.json_reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})

    def do_POST(self):
        if not self.is_local():
            return
        if self.path != "/api/analyze":
            self.json_reply(HTTPStatus.NOT_FOUND, {"error": "Ruta desconocida."})
            return
        try:
            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data;") or "\r" in content_type or "\n" in content_type:
                raise ValueError("Carga los documentos desde el formulario del panel.")
            content_length = int(self.headers.get("Content-Length", "0"))
            if not 0 < content_length <= MAX_UPLOAD_BYTES:
                raise ValueError("La carga debe contener archivos y ocupar como máximo 96 MB en total.")
            body = self.rfile.read(content_length)
            if len(body) != content_length:
                raise ValueError("La carga se interrumpió. Vuelve a seleccionar y cargar los archivos.")
            mime_header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
            message = BytesParser(policy=policy.default).parsebytes(mime_header + body)
            if not message.is_multipart() or message.defects:
                raise ValueError("La carga multipart está incompleta o es inválida.")

            with TemporaryDirectory(prefix="lumina-") as workdir:
                report = self.analyze(message, Path(workdir))
            self.json_reply(HTTPStatus.OK, report)
        except (ValueError, OSError) as exc:
            self.json_reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})

    def analyze(self, message, workdir):
        documents = workdir / "mandatos"
        documents.mkdir()
        output = workdir / "output"
        output.mkdir()
        uploaded_profile = workdir / "perfil_empresa.json"
        filenames = []
        seen_names = set()
        for part in message.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            form_name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if not filename:
                continue
            filename = upload_filename(filename)
            if part.get_content_type() == "message/rfc822" and part.is_multipart():
                # Los navegadores suelen enviar los archivos .eml con este tipo MIME.
                data = part.get_payload(0).as_bytes(policy=policy.SMTPUTF8)
            else:
                data = part.get_payload(decode=True)
            if not data:
                raise ValueError(f"El archivo {filename} está vacío.")
            if form_name == "profile":
                if uploaded_profile.exists() or Path(filename).suffix.lower() != ".json" or len(data) > MAX_PROFILE_BYTES:
                    raise ValueError("Elige un único perfil .json de hasta 1 MB.")
                uploaded_profile.write_bytes(data)
            elif form_name == "documents":
                if not is_mandate_filename(filename):
                    raise ValueError(f"El archivo {filename} no es un documento de mandato admitido.")
                key = filename.casefold()
                if key in seen_names:
                    raise ValueError(f"Hay más de un archivo llamado {filename}.")
                if len(filenames) >= MAX_FILES:
                    raise ValueError("Selecciona hasta 50 documentos por análisis.")
                seen_names.add(key)
                filenames.append(filename)
                (documents / filename).write_bytes(data)
        if not filenames:
            raise ValueError("Selecciona al menos un documento para analizar.")
        profile = uploaded_profile if uploaded_profile.is_file() else self.server.config.profile
        if not profile.is_file():
            raise ValueError("Carga el perfil de empresa .json para calcular la aplicabilidad.")

        records = run_analysis(documents, profile, output)
        summary = (output / "resumen.md").read_text(encoding="utf-8-sig")
        return report_payload(records, summary, "Carga desde el navegador", filenames)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int, help="Puerto local (por defecto, 8765)")
    parser.add_argument("--output", default=ROOT / "output", type=Path, help="Carpeta con el informe a consultar")
    parser.add_argument("--profile", default=ROOT / "data" / "perfil_empresa.json", type=Path, help="Perfil para cargas sin un JSON propio")
    config = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", config.port), Handler) as server:
        server.config = config
        print(f"Panel Lumina: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
