"""Local, read-only ingestion for mandate documents."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from zipfile import BadZipFile, ZipFile


SUPPORTED_EXTENSIONS = frozenset({".txt", ".md", ".markdown", ".pdf", ".docx", ".eml", ".json"})
_JSON_METADATA_FILES = {"perfil_empresa.json", "ejemplo_salida_esperada.json", "mandatos.json"}
_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DOCX_XML_LIMIT = 64 * 1024 * 1024


@dataclass(frozen=True)
class SourcePage:
    number: int | None
    text: str


@dataclass(frozen=True)
class SourceDocument:
    path: Path
    text: str
    pages: tuple[SourcePage, ...] = ()
    unreadable_pages: tuple[int, ...] = ()


class IngestError(ValueError):
    """An input is unavailable, unreadable, or unsupported."""


def is_mandate_filename(name: str) -> bool:
    """Return whether a basename belongs in a directory batch."""

    return (
        Path(name).suffix.lower() in SUPPORTED_EXTENSIONS
        and name.lower() not in _JSON_METADATA_FILES
        and not name.startswith((".", "~$"))
    )


def load_documents(input_path: Path, *, skip_paths: tuple[Path, ...] = ()) -> list[SourceDocument]:
    """Load a single source or discover supported sources below a directory."""

    input_path = Path(input_path)
    try:
        skipped = {path.resolve() for path in skip_paths}
        if input_path.is_file():
            paths = [input_path] if input_path.resolve() not in skipped else []
        elif input_path.is_dir():
            paths = sorted(
                (
                    path
                    for path in input_path.rglob("*")
                    if is_mandate_filename(path.name)
                    and all(not part.startswith((".", "~$")) for part in path.relative_to(input_path).parts[:-1])
                    and not path.is_symlink()
                    and path.is_file()
                    and path.resolve() not in skipped
                ),
                key=lambda path: (path.as_posix().casefold(), path.as_posix()),
            )
        else:
            raise IngestError(f"No se encuentra la entrada: {input_path}")
    except OSError as exc:
        raise IngestError(f"No se puede abrir {input_path}: {exc}") from exc

    if not paths:
        raise IngestError(f"No hay archivos de mandato compatibles en {input_path}")

    documents = []
    errors = []
    for path in paths:
        try:
            documents.append(_read_document(path))
        except (IngestError, OSError) as exc:
            errors.append(f"{path}: {exc}")

    if errors:
        raise IngestError("No se pudo leer el lote. Corrige estos archivos:\n" + "\n".join(errors))
    return documents


def _clean_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _read_document(path: Path) -> SourceDocument:
    if path.suffix.lower() == ".pdf":
        return _read_pdf(path)

    text = _clean_text(_read_text_source(path))
    if not any(character.isalnum() for character in text):
        raise IngestError("El archivo no contiene texto legible.")
    return SourceDocument(path, text)


def _read_text_source(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".markdown"}:
        return _decode_text(path.read_bytes())
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".eml":
        return _read_email(path)
    if suffix == ".json":
        return _read_json(path)
    raise IngestError(f"La extensión {suffix or '(sin extensión)'} no es compatible.")


def _decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        encoding = "utf-32"
    elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    if encoding == "utf-8-sig" and b"\x00" in raw:
        raise IngestError("El archivo parece binario. Guárdalo como texto UTF-8.")
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError as exc:
        if encoding != "utf-8-sig" or raw.startswith(b"\xef\xbb\xbf"):
            raise IngestError("La codificación indicada en el archivo es inválida. Guárdalo como UTF-8.") from exc
        try:
            text = raw.decode("cp1252")
        except UnicodeDecodeError:
            raise IngestError("No se reconoce la codificación. Guarda el archivo como UTF-8.") from exc
    if "\x00" in text:
        raise IngestError("El archivo contiene caracteres nulos. Guárdalo como texto UTF-8.")
    return text


def _has_readable_pdf_text(text: str) -> bool:
    return any(character.isalpha() for character in text)


def _read_pdf(path: Path) -> SourceDocument:
    try:
        from pypdf import PdfReader
        from pypdf.errors import DependencyError, PdfReadError
    except ImportError as exc:
        raise IngestError("Para leer PDF instala las dependencias de requirements.txt.") from exc

    damaged_pdf = (PdfReadError, ValueError, EOFError, KeyError, TypeError, IndexError, NotImplementedError, RecursionError)
    pages = []
    unreadable = []
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted and not reader.decrypt(""):
                raise IngestError("El PDF requiere contraseña. Abre una copia autorizada sin protección.")
            for index in range(len(reader.pages)):
                number = index + 1
                try:
                    page = reader.pages[index]
                    text = _pdf_page_text(page, damaged_pdf)
                    if not text and page.get("/Contents") is not None:
                        unreadable.append(number)
                except damaged_pdf:
                    text = ""
                    unreadable.append(number)
                pages.append(SourcePage(number, text))
    except IngestError:
        raise
    except DependencyError as exc:
        raise IngestError("El PDF utiliza una protección que necesita un lector adicional. Abre una copia autorizada sin protección.") from exc
    except damaged_pdf as exc:
        raise IngestError("No se pudo decodificar el PDF. Verifica que el archivo esté completo.") from exc

    text = "\n\n".join(page.text for page in pages if page.text)
    if not text:
        raise IngestError("El PDF no tiene una capa de texto legible. Aplica OCR o usa la versión de texto.")
    return SourceDocument(path, text, tuple(pages), tuple(unreadable))


def _pdf_page_text(page, damaged_pdf: tuple[type[Exception], ...]) -> str:
    for mode in ("layout", "plain"):
        try:
            text = _clean_text(page.extract_text(extraction_mode=mode) or "")
        except damaged_pdf:
            continue
        if _has_readable_pdf_text(text):
            return text
    return ""


def _read_docx(path: Path) -> str:
    try:
        with ZipFile(path) as archive:
            part = archive.getinfo("word/document.xml")
            if part.file_size > _DOCX_XML_LIMIT:
                raise IngestError("El contenido textual del DOCX supera 64 MiB.")
            root = ElementTree.fromstring(archive.read(part))
    except (BadZipFile, KeyError, RuntimeError, NotImplementedError, ElementTree.ParseError) as exc:
        raise IngestError("No se pudo leer el DOCX. Abre el documento y vuelve a guardarlo como DOCX.") from exc

    lines = []
    for paragraph in root.iter(_WORD_NS + "p"):
        fragments = []
        for node in paragraph.iter():
            if node.tag == _WORD_NS + "t":
                fragments.append(node.text or "")
            elif node.tag == _WORD_NS + "tab":
                fragments.append("\t")
            elif node.tag in {_WORD_NS + "br", _WORD_NS + "cr"}:
                fragments.append("\n")
        lines.append("".join(fragments))
    return "\n".join(lines)


def _read_email(path: Path) -> str:
    with path.open("rb") as stream:
        message = BytesParser(policy=policy.default).parse(stream)

    plain = message.get_body(preferencelist=("plain",))
    if plain is None:
        raise IngestError("El correo no tiene un cuerpo de texto plano. Exporta el mandato como TXT o PDF.")
    try:
        body = plain.get_content()
    except (LookupError, UnicodeError) as exc:
        raise IngestError("No se reconoce la codificación del correo. Exporta el texto como UTF-8.") from exc

    if not body.strip():
        raise IngestError("El cuerpo de texto plano del correo está vacío. Carga el mandato adjunto directamente.")
    subject = message.get("Subject")
    return f"Subject: {subject}\n\n{body}" if subject else body


def _read_json(path: Path) -> str:
    try:
        data = json.loads(_decode_text(path.read_bytes()))
    except json.JSONDecodeError as exc:
        raise IngestError(f"JSON inválido en la línea {exc.lineno}, columna {exc.colno}.") from exc
    if not isinstance(data, dict):
        raise IngestError("El JSON debe contener un solo objeto de mandato.")

    for key in ("text", "content", "body", "mandate_text", "texto", "contenido"):
        content = data.get(key)
        if isinstance(content, str) and content.strip():
            return content
    raise IngestError("El JSON necesita el texto fuente en text, content, body, mandate_text, texto o contenido.")
