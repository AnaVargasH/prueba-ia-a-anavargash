"""Run the local Lumina dashboard on the loopback interface."""

from argparse import ArgumentParser
from collections import OrderedDict
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4

from lumina.actions import build_actions
from lumina.chat import consult
from lumina.excel import export_xlsx
from lumina.gemini import GeminiError, GeminiSession, GeminiSettings
from lumina.ingest import is_mandate_filename
from lumina.report import executive_summary
from lumina.schema import records_digest, validate_records
from lumina.security import has_embedded_secret, safe_filename
from lumina.word import export_docx
from run import run_analysis


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/search.js": ("search.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_UPLOAD_BYTES = 96 * 1024 * 1024
MAX_PROFILE_BYTES = 1024 * 1024
MAX_FILES = 50
VALID_FILENAME = re.compile(r'^[^<>:"/\\|?*\x00-\x1f]+$')
WINDOWS_DEVICE = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])", re.IGNORECASE)


class ReportStore:
    def __init__(self) -> None:
        self.reports = OrderedDict()
        self.lock = Lock()

    def register(self, report: dict) -> dict:
        key = uuid4().hex
        with self.lock:
            report["id"] = key
            self.reports[key] = report
            if len(self.reports) > 8:
                self.reports.popitem(last=False)
        return report

    def get(self, key) -> dict:
        with self.lock:
            if not isinstance(key, str) or key not in self.reports:
                raise ValueError("El informe caducó. Vuelve a cargar la corrida en el panel.")
            self.reports.move_to_end(key)
            return self.reports[key]


def report_payload(records: list[dict], summary: str, source: str, files: list[str], sidecar: dict | None = None) -> dict:
    validate_records(records)
    if sidecar is not None and (not isinstance(sidecar, dict) or not isinstance(sidecar.get("metadata"), dict)):
        raise ValueError("analisis.json debe contener los metadatos del lote.")
    if has_embedded_secret(json.dumps(records, ensure_ascii=False)) or has_embedded_secret(summary):
        raise ValueError("El reporte guardado contiene un valor que requiere revisión de seguridad.")
    sidecar = sidecar or {}
    metadata = {"mode": "unknown", "reference_date": None, "dataset": "unspecified", "warnings": [], **sidecar.get("metadata", {})}
    details = sidecar.get("details")
    if (not isinstance(details, list) or len(details) != len(records)
            or metadata.get("records_sha256") != records_digest(records)):
        details = [{"summary": "", "evidence": record["evidence"], "cloud_allowed": False} for record in records]
        if sidecar:
            metadata = {"mode": "unknown", "dataset": "unspecified", "reference_date": None,
                        "warnings": ["El detalle guardado no corresponde a este JSON. Vuelve a generar la corrida."]}
    return {
        "records": records,
        "summary": summary,
        "source": source,
        "files": [safe_filename(name) for name in files],
        "metadata": metadata,
        "details": details,
        "actions": build_actions(records, details),
    }


def gemini_status(server, *, check: bool = False) -> dict:
    try:
        settings = GeminiSettings.load()
    except GeminiError as exc:
        return {"configured": False, "model": None, "connection": "error", "message": str(exc)}
    signature = sha256((settings.key + "\n" + settings.model).encode()).digest()
    connection = "not_checked" if settings.key else "missing_key"
    message = "" if settings.key else "Configura una clave en el archivo .env para habilitar Gemini."
    if check and settings.key:
        try:
            session = GeminiSession(settings)
            try:
                session.check()
            finally:
                session.close()
            connection, message = "connected", "Se verificó acceso a los metadatos del modelo."
        except GeminiError as exc:
            connection, message = "error", str(exc)
        server.gemini_connection = (signature, connection, message)
    else:
        active = getattr(server, "gemini_connection", None)
        if active and active[0] == signature:
            _, connection, message = active
    return {"configured": bool(settings.key), "model": settings.model, "connection": connection, "message": message,
            "max_calls": settings.max_calls, "chunks_per_document": settings.chunks_per_document}


def upload_filename(raw_name: str | None) -> str:
    if not raw_name or len(raw_name) > 180 or raw_name.rstrip(" .") != raw_name:
        raise ValueError("Uno de los archivos tiene un nombre vacío, inválido o demasiado largo.")
    if not VALID_FILENAME.fullmatch(raw_name) or WINDOWS_DEVICE.fullmatch(raw_name.split(".", 1)[0].rstrip()):
        raise ValueError("Uno de los archivos tiene un nombre inválido. Renómbralo y vuelve a cargarlo.")
    return raw_name


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, content, content_type, filename=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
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
        if path == "/api/status":
            self.json_reply(HTTPStatus.OK, gemini_status(self.server))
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
                summary_path = config.output / "resumen.md"
                summary = summary_path.read_text(encoding="utf-8-sig") if summary_path.is_file() else ""
                sidecar_path = config.output / "analisis.json"
                sidecar = json.loads(sidecar_path.read_text(encoding="utf-8-sig")) if sidecar_path.is_file() else None
                report = self.server.reports.register(report_payload(records, summary, "Salida de la terminal", [], sidecar))
            self.json_reply(HTTPStatus.OK, {"report": report, "defaultProfile": config.profile.is_file(),
                                            "status": gemini_status(self.server)})
        except (ValueError, OSError) as exc:
            self.error_reply(exc)

    def do_POST(self):
        if not self.is_local():
            return
        if self.path not in {"/api/analyze", "/api/check", "/api/chat", "/api/export"}:
            self.json_reply(HTTPStatus.NOT_FOUND, {"error": "Ruta desconocida."})
            return
        try:
            if self.path != "/api/analyze":
                self.handle_json_request()
                return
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
            self.json_reply(HTTPStatus.OK, self.server.reports.register(report))
        except (ValueError, OSError) as exc:
            self.error_reply(exc)

    def error_reply(self, exc):
        problem = str(exc)
        if has_embedded_secret(problem):
            problem = "La entrada contiene un valor que requiere revisión de seguridad."
        self.json_reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": problem})

    def handle_json_request(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
            raise ValueError("La solicitud debe usar JSON con un tamaño válido.")
        payload = json.loads(self.rfile.read(size))
        if not isinstance(payload, dict):
            raise ValueError("La solicitud debe ser un objeto JSON.")
        if self.path == "/api/check":
            self.json_reply(HTTPStatus.OK, gemini_status(self.server, check=True))
            return
        report = self.server.reports.get(payload.get("report_id"))
        if self.path == "/api/chat":
            answer = consult(report, payload.get("question"), mode=payload.get("mode", "local"),
                             allow_external=payload.get("allow_external") is True)
            self.json_reply(HTTPStatus.OK, answer)
            return
        self.export(report, payload)

    def export(self, report, payload):
        indices = payload.get("indices")
        if indices is None:
            indices = list(range(len(report["records"])))
        if (not isinstance(indices, list) or len(indices) > len(report["records"])
                or any(type(index) is not int or not 0 <= index < len(report["records"]) for index in indices)):
            raise ValueError("La selección incluye índices de mandatos inválidos.")
        order = sorted(set(indices))
        records = [report["records"][index] for index in order]
        details = [report["details"][index] for index in order]
        metadata = report["metadata"]
        actions = build_actions(records, details)
        fmt = payload.get("format")
        if fmt == "xlsx":
            result = export_xlsx(records, actions, metadata, details=details)
            media, name = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "mandatos.xlsx"
        elif fmt == "docx":
            result = export_docx(records, actions, metadata, details=details)
            media, name = "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "informe_ejecutivo.docx"
        elif fmt == "md":
            result = executive_summary(records, metadata, details).encode("utf-8")
            media, name = "text/markdown; charset=utf-8", "resumen.md"
        elif fmt == "json":
            result = json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8")
            media, name = "application/json; charset=utf-8", "mandatos.json"
        else:
            raise ValueError("Formato de exportación desconocido.")
        self.reply(HTTPStatus.OK, result, media, name)

    def analyze(self, message, workdir):
        documents = workdir / "mandatos"
        documents.mkdir()
        output = workdir / "output"
        output.mkdir()
        uploaded_profile = workdir / "perfil_empresa.json"
        filenames = []
        options = {}
        seen_names = set()
        for part in message.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            form_name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if not filename:
                if form_name in {"mode", "allow_external", "dataset"}:
                    value = part.get_payload(decode=True) or b""
                    if len(value) > 30 or form_name in options:
                        raise ValueError("Opciones de análisis inválidas.")
                    options[form_name] = value.decode("ascii").strip()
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

        records = run_analysis(documents, profile, output, mode=options.get("mode", "local"),
                               allow_external=options.get("allow_external") in {"true", "on", "1"},
                               dataset=options.get("dataset", "unspecified"))
        summary = (output / "resumen.md").read_text(encoding="utf-8-sig")
        sidecar = json.loads((output / "analisis.json").read_text(encoding="utf-8"))
        return report_payload(records, summary, "Carga desde el navegador", filenames, sidecar)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int, help="Puerto local (por defecto, 8765)")
    parser.add_argument("--output", default=ROOT / "output", type=Path, help="Carpeta con el informe a consultar")
    parser.add_argument("--profile", default=ROOT / "data" / "perfil_empresa.json", type=Path, help="Perfil para cargas sin un JSON propio")
    config = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", config.port), Handler) as server:
        server.config = config
        server.reports = ReportStore()
        print(f"Panel Lumina: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
