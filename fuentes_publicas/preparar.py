"""Prepara copias locales y un extracto de las fuentes públicas verificadas."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError


ARCHIVOS = Path(__file__).resolve().parent / "archivos"
MAX_PDF_BYTES = 32 * 1024 * 1024
MASTERCARD_BASE = "https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/"
CONFIDENCIAL = re.compile(r"\b(?:visa confidential|mastercard confidential|proprietary and confidential)\b", re.I)
EDICION = re.compile(
    r"\b(?:\d{1,2} )?(?:January|February|March|April|May|June|July|August|September|October|November|December) 20\d{2}\b",
    re.I,
)


@dataclass(frozen=True)
class Fuente:
    archivo: str
    titulo: str
    url: str


VISA = Fuente(
    "visa-merchant-data-standards-manual.pdf",
    "Visa Merchant Data Standards Manual",
    "https://usa.visa.com/dam/VCOM/download/merchants/visa-merchant-data-standards-manual.pdf",
)
MASTERCARD = (
    Fuente("mastercard-rules.pdf", "Mastercard Rules", MASTERCARD_BASE + "mastercard-rules.pdf"),
    Fuente("transaction-processing-rules.pdf", "Transaction Processing Rules", MASTERCARD_BASE + "transaction-processing-rules.pdf"),
)


class SoloEnlaceVerificado(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Una URL nueva requiere revisar de nuevo la edición y su clasificación.
        return None


def _contenido(fuente: Fuente, desde: Path | None, actualizar: bool) -> bytes:
    destino = ARCHIVOS / fuente.archivo
    origen = desde / fuente.archivo if desde else destino
    if desde or (destino.is_file() and not actualizar):
        with origen.open("rb") as archivo:
            return archivo.read(MAX_PDF_BYTES + 1)
    solicitud = Request(fuente.url, headers={"Accept": "application/pdf", "User-Agent": "Lumina-Mandate-Intelligence/1.0"})
    with build_opener(SoloEnlaceVerificado()).open(solicitud, timeout=30) as respuesta:
        return respuesta.read(MAX_PDF_BYTES + 1)


def _texto_pagina(lector: PdfReader, indice: int) -> str:
    return " ".join((lector.pages[indice].extract_text() or "").split())


def _verificar(fuente: Fuente, contenido: bytes) -> tuple[PdfReader, str]:
    if len(contenido) > MAX_PDF_BYTES or not contenido.startswith(b"%PDF-"):
        raise ValueError("Se esperaba un PDF legible de hasta 32 MiB.")
    lector = PdfReader(BytesIO(contenido))
    if lector.is_encrypted or not lector.pages:
        raise ValueError("El PDF requiere una copia de acceso público con páginas legibles.")
    portada = _texto_pagina(lector, 0)
    preliminares = " ".join(_texto_pagina(lector, i) for i in range(min(3, len(lector.pages))))
    if CONFIDENCIAL.search(preliminares):
        raise ValueError("La edición contiene una marca de confidencialidad.")
    if fuente.titulo.casefold() not in portada.casefold():
        raise ValueError("La portada y el título esperado no coinciden.")
    if fuente == VISA and "visa public" not in portada.casefold():
        raise ValueError("El manual no tiene la marca pública esperada en portada.")
    if not (edicion := EDICION.search(portada)):
        raise ValueError("No se pudo identificar la edición en la portada.")
    return lector, edicion.group()


def _escribir(destino: Path, contenido: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = None
    try:
        with NamedTemporaryFile(dir=destino.parent, delete=False) as archivo:
            temporal = Path(archivo.name)
            archivo.write(contenido)
        temporal.replace(destino)
    finally:
        if temporal:
            temporal.unlink(missing_ok=True)


def _extracto_visa(lector: PdfReader, edicion: str) -> dict:
    indice = next((i for i in range(min(16, len(lector.pages)))
                   if "summary of changes for this edition" in _texto_pagina(lector, i).casefold()), None)
    if indice is None:
        raise ValueError("No se encontró la sección Summary of Changes for this Edition.")
    destino = ARCHIVOS / "extractos" / "visa-mds-resumen-cambios.pdf"
    escritor = PdfWriter()
    escritor.add_page(lector.pages[indice])
    escritor.add_metadata({
        "/Title": f"{VISA.titulo} · Summary of Changes",
        "/Subject": f"{edicion} · página física {indice + 1} del original · {VISA.url}",
    })
    buffer = BytesIO()
    escritor.write(buffer)
    _escribir(destino, buffer.getvalue())
    return {
        "archivo": destino.relative_to(ARCHIVOS).as_posix(),
        "pagina_extracto": 1,
        "pagina_fisica_original": indice + 1,
        "pagina_impresa_original": 2 if edicion.casefold() == "october 2026" and indice == 4 else None,
        "seccion": "Summary of Changes for this Edition",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incluir-mastercard", action="store_true", help="incluye los dos manuales públicos de Mastercard")
    parser.add_argument("--desde", type=Path, help="usa PDF ya descargados con sus nombres originales")
    parser.add_argument("--actualizar", action="store_true", help="descarga otra vez las copias locales existentes")
    args = parser.parse_args()
    if args.desde and args.actualizar:
        parser.error("--desde y --actualizar se usan por separado.")
    fuentes = (VISA, *MASTERCARD) if args.incluir_mastercard else (VISA,)
    manifesto = []
    errores = 0
    for fuente in fuentes:
        try:
            contenido = _contenido(fuente, args.desde, args.actualizar)
            lector, edicion = _verificar(fuente, contenido)
            detalle = {
                "archivo": fuente.archivo, "titulo": fuente.titulo, "url": fuente.url, "edicion": edicion,
                "paginas": len(lector.pages), "sha256": sha256(contenido).hexdigest(),
            }
            if fuente == VISA:
                detalle["extracto"] = _extracto_visa(lector, edicion)
            _escribir(ARCHIVOS / fuente.archivo, contenido)
            manifesto.append(detalle)
            print(f"{fuente.archivo} · {edicion} · {len(lector.pages)} páginas")
        except (URLError, OSError, PdfReadError, ValueError) as exc:
            errores += 1
            print(f"{fuente.archivo} · {exc}", file=sys.stderr)
    if manifesto:
        _escribir(ARCHIVOS / "manifiesto.json", (json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return int(bool(errores))


if __name__ == "__main__":
    sys.exit(main())
