"""Run the local Lumina dashboard on the loopback interface."""

from argparse import ArgumentParser
from collections import OrderedDict
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import webbrowser

from lumina.actions import build_actions
from lumina.chat import consult
from lumina.excel import export_xlsx
from lumina.gemini import GeminiError, GeminiSession, GeminiSettings
from lumina.ingest import is_mandate_filename
from lumina.profile import load_profile
from lumina.report import executive_summary
from lumina.schema import records_digest, validate_records
from lumina.security import has_embedded_secret, safe_filename
from lumina.word import export_docx
from run import run_analysis


ROOT = Path(__file__).resolve().parent
DEMO_INPUT = ROOT / "examples" / "mandatos"
NEW_INPUT = ROOT / "examples" / "mandatos_nuevos"
DEMO_PROFILE = ROOT / "examples" / "perfil_demostracion.json"
PUBLIC_RESULTS = ROOT / "fuentes_publicas" / "resultados"
HISTORY_ID = re.compile(r"run-[a-f0-9]{32}")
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
    def __init__(self, history: Path | None = None, builtins: dict | None = None, default_batch_id: str = "demo") -> None:
        self.reports = OrderedDict()
        self.lock = Lock()
        self.history = history
        self.builtins = builtins or {}
        self.default_batch_id = default_batch_id

    def register(self, report: dict) -> dict:
        key = uuid4().hex
        with self.lock:
            report = {**report, "id": key}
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

    def save_batch(self, report: dict) -> dict:
        if self.history is None:
            return self.register(report)
        key = f"run-{uuid4().hex}"
        label = "Análisis guardado"
        if report["files"]:
            name = report["files"][0]
            label = f"Carga · {name[:44]}{'…' if len(name) > 44 else ''}"
        info = batch_info(key, report, label, datetime.now(timezone.utc).isoformat())
        saved = {
            "batch": info, "records": report["records"], "summary": report["summary"], "files": report["files"],
            "sidecar": {"metadata": report["metadata"], "details": report["details"]},
        }
        self.history.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.history, prefix=".pendiente-", delete=False) as stream:
                temp = Path(stream.name)
                json.dump(saved, stream, ensure_ascii=False, allow_nan=False)
            temp.replace(self.history / f"{key}.json")
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return self.register({**report, "batch_id": key})

    def _read_saved(self, path: Path) -> dict:
        if not HISTORY_ID.fullmatch(path.stem) or path.is_symlink() or not path.is_file():
            raise ValueError("El lote guardado no está disponible.")
        saved = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(saved, dict) or not isinstance(saved.get("batch"), dict)
                or saved["batch"].get("id") != path.stem or not isinstance(saved.get("records"), list)
                or not isinstance(saved.get("summary"), str) or not isinstance(saved.get("files"), list)
                or not all(isinstance(name, str) for name in saved["files"]) or not isinstance(saved.get("sidecar"), dict)):
            raise ValueError("El lote guardado tiene un formato inválido.")
        return saved

    def select(self, key: str | None = None) -> dict:
        key = self.default_batch_id if key is None else key
        if key in self.builtins:
            report = self.builtins[key]
        elif self.history is not None and HISTORY_ID.fullmatch(key):
            saved = self._read_saved(self.history / f"{key}.json")
            report = report_payload(saved["records"], saved["summary"], "Análisis guardado", saved["files"], saved["sidecar"])
        else:
            raise ValueError("Selecciona un lote disponible en el panel.")
        return self.register({**report, "batch_id": key})

    def catalog(self) -> dict:
        batches = [batch_info(key, report, report["source"]) for key, report in self.builtins.items()]
        saved_batches = []
        for path in self.history.glob("run-*.json") if self.history is not None else ():
            try:
                saved = self._read_saved(path)
                info = saved["batch"]
                if isinstance(info.get("created_at"), str) and isinstance(info.get("label"), str):
                    saved_batches.append(info)
            except (ValueError, OSError):
                continue
        batches.extend(sorted(saved_batches, key=lambda info: info["created_at"], reverse=True))
        return {"batches": batches, "default_batch_id": self.default_batch_id}


def batch_info(key: str, report: dict, label: str, created_at: str | None = None) -> dict:
    return {"id": key, "label": label, "dataset": report["metadata"]["dataset"],
            "record_count": len(report["records"]), "created_at": created_at}


def report_payload(records: list[dict], summary: str, source: str, files: list[str], sidecar: dict | None = None) -> dict:
    validate_records(records)
    if sidecar is not None and (not isinstance(sidecar, dict) or not isinstance(sidecar.get("metadata"), dict)):
        raise ValueError("analisis.json debe contener los metadatos del lote.")
    if any(has_embedded_secret(value) for value in (json.dumps(records, ensure_ascii=False), summary,
                                                     json.dumps(sidecar, ensure_ascii=False))):
        raise ValueError("El reporte guardado contiene un valor que requiere revisión de seguridad.")
    sidecar = sidecar or {}
    metadata = {"mode": "unknown", "reference_date": None, "dataset": "unspecified", "warnings": [], **sidecar.get("metadata", {})}
    details = sidecar.get("details")
    if (not isinstance(details, list) or len(details) != len(records) or not all(isinstance(detail, dict) for detail in details)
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


def read_report(directory: Path, label: str) -> dict | None:
    result_path = directory / "mandatos.json"
    if not result_path.is_file():
        return None
    records = json.loads(result_path.read_text(encoding="utf-8-sig"))
    summary_path = directory / "resumen.md"
    summary = summary_path.read_text(encoding="utf-8-sig") if summary_path.is_file() else ""
    sidecar_path = directory / "analisis.json"
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8-sig")) if sidecar_path.is_file() else None
    return report_payload(records, summary, label, [], sidecar)


def _usable_report(directory: Path, label: str) -> dict | None:
    try:
        return read_report(directory, label)
    except (OSError, ValueError):
        return None


def initial_reports(history: Path, terminal_path: Path | None = None) -> ReportStore:
    try:
        profile = load_profile(DEMO_PROFILE)
    except ValueError:
        profile = None

    def example_batch(input_path: Path, stored: dict | None, cache: Path, label: str) -> dict | None:
        filenames = {path.name for path in input_path.iterdir() if path.is_file() and is_mandate_filename(path.name)}
        for report in (stored, _usable_report(cache, label)):
            if not report or len(report["records"]) != len(filenames):
                continue
            meta = report["metadata"]
            if (meta["dataset"] == "synthetic" and meta["mode"] == "local" and meta.get("source") == input_path.name
                    and (profile is None or (meta.get("company") == profile.company
                                             and meta.get("reference_date") == profile.reference_date.isoformat()))
                    and {detail.get("file") for detail in report["details"]} == filenames):
                return report
        if profile is not None:
            run_analysis(input_path, DEMO_PROFILE, cache, mode="local", dataset="synthetic")
            return read_report(cache, label)
        return None

    committed = _usable_report(ROOT / "output", "Demostración")
    demo = example_batch(DEMO_INPUT, committed, history / "demostracion", "Demostración")
    new_label = "Mandatos nuevos de prueba"
    new = example_batch(NEW_INPUT, _usable_report(ROOT / "output_nuevo", new_label), history / "mandatos_nuevos", new_label)
    builtins = {key: value for key, value in (("demo", demo), ("synthetic-new", new)) if value is not None}
    public = _usable_report(PUBLIC_RESULTS, "Documentos públicos")
    if public and public["metadata"]["dataset"] == "public":
        builtins["public"] = public
    manual = _usable_report(ROOT / "output_publico" / "manual_validado", "Visa · Manual público")
    if manual and manual["metadata"]["dataset"] == "public":
        builtins["public-manual"] = manual
    default_id = next(iter(builtins), "demo")
    terminal = _usable_report(terminal_path, "Salida de la terminal") if terminal_path else committed
    if terminal and (not demo or terminal["metadata"].get("records_sha256") != demo["metadata"].get("records_sha256")):
        builtins["terminal"] = {**terminal, "source": "Salida de la terminal"}
        if terminal_path or not demo:
            default_id = "terminal"
    return ReportStore(history, builtins, default_id)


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


def saved_profile(config) -> Path | None:
    history = getattr(config, "history", None)
    return history / "perfil_activo.json" if history is not None else None


def active_profile(config) -> tuple[Path, str]:
    saved = saved_profile(config)
    return (saved, "custom") if saved is not None and saved.exists() else (config.profile, "default")


def profile_status(config) -> dict:
    path, source = active_profile(config)
    try:
        profile = load_profile(path)
        if has_embedded_secret(profile.company):
            raise ValueError("Posible credencial en el nombre de la empresa.")
    except ValueError:
        return {"valid": False, "company": None, "reference_date": None, "source": source,
                "message": "No hay un perfil de empresa válido. Selecciona un archivo JSON en Configuración."}
    return {"valid": True, "company": profile.company or "Empresa sin nombre", "reference_date": profile.reference_date.isoformat(),
            "source": source, "message": "Perfil incluido de Lumina Pay para demostración." if path == DEMO_PROFILE else ""}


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
        url = urlsplit(self.path)
        path = url.path
        if path in ASSETS:
            filename, content_type = ASSETS[path]
            self.reply(HTTPStatus.OK, (ROOT / "web" / filename).read_bytes(), content_type)
            return
        if path == "/api/status":
            self.json_reply(HTTPStatus.OK, gemini_status(self.server))
            return
        if path == "/api/profile":
            self.json_reply(HTTPStatus.OK, profile_status(self.server.config))
            return
        if path == "/api/batches":
            self.json_reply(HTTPStatus.OK, self.server.reports.catalog())
            return
        if path != "/api/report":
            self.json_reply(HTTPStatus.NOT_FOUND, {"error": "Ruta desconocida."})
            return

        config = self.server.config
        try:
            store = self.server.reports
            requested = parse_qs(url.query, keep_blank_values=True).get("batch", [None])[0]
            if requested is not None or store.builtins:
                report = store.select(requested)
            else:
                report = read_report(config.output, "Salida de la terminal") if config.output else None
                if report:
                    report = store.register(report)
            profile = profile_status(config)
            self.json_reply(HTTPStatus.OK, {"report": report, "defaultProfile": profile["valid"], "profile": profile,
                                            "status": gemini_status(self.server)})
        except (ValueError, OSError) as exc:
            self.error_reply(exc)

    def do_POST(self):
        if not self.is_local():
            return
        if self.path not in {"/api/analyze", "/api/check", "/api/chat", "/api/export", "/api/profile"}:
            self.json_reply(HTTPStatus.NOT_FOUND, {"error": "Ruta desconocida."})
            return
        try:
            if self.path == "/api/profile" and self.headers.get_content_type() == "multipart/form-data":
                self.change_profile(self.read_multipart(MAX_PROFILE_BYTES + 4096))
                return
            if self.path != "/api/analyze":
                self.handle_json_request()
                return
            message = self.read_multipart(MAX_UPLOAD_BYTES)
            with TemporaryDirectory(prefix="lumina-") as workdir:
                report = self.analyze(message, Path(workdir))
            self.json_reply(HTTPStatus.OK, self.server.reports.save_batch(report))
        except (ValueError, OSError) as exc:
            self.error_reply(exc)

    def read_multipart(self, limit):
        content_type = self.headers.get("Content-Type", "")
        if not content_type.lower().startswith("multipart/form-data;") or "\r" in content_type or "\n" in content_type:
            raise ValueError("Carga los archivos desde el formulario del panel.")
        content_length = int(self.headers.get("Content-Length", "0"))
        if not 0 < content_length <= limit:
            raise ValueError("La carga está vacía o excede el tamaño permitido.")
        body = self.rfile.read(content_length)
        if len(body) != content_length:
            raise ValueError("La carga se interrumpió. Vuelve a seleccionar los archivos.")
        mime_header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
        message = BytesParser(policy=policy.default).parsebytes(mime_header + body)
        if not message.is_multipart() or message.defects:
            raise ValueError("La carga multipart está incompleta o es inválida.")
        return message

    def change_profile(self, message):
        parts = list(message.iter_parts())
        if (len(parts) != 1 or parts[0].get_param("name", header="content-disposition") != "profile"
                or Path(upload_filename(parts[0].get_filename())).suffix.lower() != ".json"):
            raise ValueError("Selecciona un único perfil JSON.")
        data = parts[0].get_payload(decode=True)
        if not data or len(data) > MAX_PROFILE_BYTES:
            raise ValueError("El perfil JSON debe contener datos y ocupar hasta 1 MB.")
        if has_embedded_secret(data.decode("utf-8-sig")):
            raise ValueError("Retira las credenciales del perfil antes de guardarlo.")
        destination = saved_profile(self.server.config)
        if destination is None:
            raise ValueError("Configura una ubicación para guardar el perfil.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=destination.parent, prefix=".perfil-", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
        try:
            load_profile(temp)
            temp.replace(destination)
        finally:
            temp.unlink(missing_ok=True)
        self.json_reply(HTTPStatus.OK, profile_status(self.server.config))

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
        if self.path == "/api/profile":
            if payload != {"reset": True}:
                raise ValueError("Selecciona un perfil en Configuración.")
            destination = saved_profile(self.server.config)
            if destination is not None:
                destination.unlink(missing_ok=True)
            self.json_reply(HTTPStatus.OK, profile_status(self.server.config))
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
        if not uploaded_profile.is_file():
            profile, _ = active_profile(self.server.config)
            try:
                uploaded_profile.write_bytes(profile.read_bytes())
                load_profile(uploaded_profile)
            except (ValueError, OSError):
                raise ValueError("No hay un perfil de empresa válido. Selecciona un archivo JSON en Configuración.") from None

        records = run_analysis(documents, uploaded_profile, output, mode=options.get("mode", "local"),
                               allow_external=options.get("allow_external") in {"true", "on", "1"},
                               dataset=options.get("dataset", "unspecified"))
        summary = (output / "resumen.md").read_text(encoding="utf-8-sig")
        sidecar = json.loads((output / "analisis.json").read_text(encoding="utf-8"))
        return report_payload(records, summary, "Carga desde el navegador", filenames, sidecar)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int, help="Puerto local (por defecto, 8765)")
    parser.add_argument("--output", type=Path, help="Carpeta de una corrida de terminal para abrirla primero")
    parser.add_argument("--profile", default=DEMO_PROFILE, type=Path, help="Perfil predeterminado del panel")
    parser.add_argument("--history", default=ROOT / "output_local" / "lotes", type=Path, help="Directorio local para conservar los lotes")
    parser.add_argument("--open-browser", action="store_true", help="Abre el panel al iniciar el servidor")
    config = parser.parse_args()
    try:
        with ThreadingHTTPServer(("127.0.0.1", config.port), Handler) as server:
            server.config = config
            server.reports = initial_reports(config.history, config.output)
            address = f"http://127.0.0.1:{server.server_port}"
            print(f"Panel Lumina: {address}", flush=True)
            if config.open_browser:
                Thread(target=webbrowser.open, args=(address,), daemon=True).start()
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except (OSError, ValueError) as exc:
        message = str(exc)
        if has_embedded_secret(message):
            message = "Revisa la configuración y los archivos de la demostración."
        parser.exit(2, f"No se pudo iniciar Lumina. {message}\n")


if __name__ == "__main__":
    main()
