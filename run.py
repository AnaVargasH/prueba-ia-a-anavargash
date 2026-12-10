"""Punto de entrada evaluado de la Pista A."""

import argparse
from pathlib import Path
import sys

from lumina.analyze import analyze_document
from lumina.ingest import load_documents
from lumina.profile import load_profile
from lumina.report import report_order, write_reports


def run_analysis(input_path: Path, profile_path: Path, output_path: Path) -> list[dict]:
    input_path, profile_path, output_path = map(Path, (input_path, profile_path, output_path))
    profile = load_profile(profile_path)
    documents = load_documents(input_path, skip_paths=(profile_path, output_path / "mandatos.json", output_path / "resumen.md"))
    results = sorted((analyze_document(source, profile) for source in documents), key=report_order)
    write_reports(results, profile, output_path)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analiza mandatos de Visa y Mastercard con un perfil de empresa.")
    parser.add_argument("--input", type=Path, required=True, help="archivo o carpeta de mandatos")
    parser.add_argument("--profile", type=Path, required=True, help="perfil JSON con reference_date")
    parser.add_argument("--output", type=Path, required=True, help="directorio para mandatos.json y resumen.md")
    args = parser.parse_args(argv)
    try:
        results = run_analysis(args.input, args.profile, args.output)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(f"{len(results)} mandatos analizados. Resultados en {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
