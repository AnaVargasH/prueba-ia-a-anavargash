"""Punto de entrada evaluado de la Pista A."""

import argparse
import json
from pathlib import Path
import sys

from lumina.gemini import MODES, GeminiSession, GeminiSettings
from lumina.pipeline import DATASETS, analyze_batch
from lumina.report import write_reports


def run_analysis(input_path: Path, profile_path: Path, output_path: Path, *,
                 mode: str = "local", allow_external: bool = False, dataset: str = "unspecified",
                 exports: bool = False) -> list[dict]:
    input_path, profile_path, output_path = map(Path, (input_path, profile_path, output_path))
    exclude = tuple(output_path / name for name in ("mandatos.json", "resumen.md", "analisis.json", "informe_ejecutivo.docx"))
    batch = analyze_batch(input_path, profile_path, skip_paths=exclude, mode=mode, allow_external=allow_external,
                          dataset=dataset)
    write_reports(batch.records, output_path, batch.sidecar(), exports=exports)
    return batch.records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analiza mandatos de Visa y Mastercard con un perfil de empresa.")
    parser.add_argument("--input", type=Path, help="archivo o carpeta de mandatos")
    parser.add_argument("--profile", type=Path, help="perfil JSON con reference_date")
    parser.add_argument("--output", type=Path, help="directorio para los resultados")
    parser.add_argument("--mode", choices=MODES, default="local", help="extracción local, Gemini o alternativa automática")
    parser.add_argument("--allow-external", action="store_true", help="autoriza enviar fragmentos elegibles a Gemini")
    parser.add_argument("--dataset", choices=DATASETS, default="unspecified", help="origen declarado del lote")
    parser.add_argument("--export", action="store_true", help="genera también el libro Excel y el informe Word")
    parser.add_argument("--check-gemini", action="store_true", help="verifica el acceso al modelo sin enviar documentos")
    args = parser.parse_args(argv)
    try:
        if args.check_gemini:
            settings = GeminiSettings.load()
            session = GeminiSession(settings)
            try:
                session.check()
            finally:
                session.close()
            print(f"Gemini accesible. Modelo {settings.model}. Se consultaron metadatos del modelo.")
            return 0
        if not all((args.input, args.profile, args.output)):
            parser.error("--input, --profile y --output son obligatorios para analizar mandatos.")
        results = run_analysis(args.input, args.profile, args.output, mode=args.mode,
                               allow_external=args.allow_external, dataset=args.dataset, exports=args.export)
        metadata = json.loads((args.output / "analisis.json").read_text(encoding="utf-8"))["metadata"]
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(f"{len(results)} mandatos analizados. Modo {metadata['mode']}. Resultados en {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
