"""Interface de linha de comando para o catálogo e validação local."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from fuel_intelligence.application.validation import validate_csv
from fuel_intelligence.domain.errors import FuelIntelligenceError
from fuel_intelligence.infrastructure.anp_catalog import (
    ANP_PAGE,
    discover_catalog,
    download_files,
    prepare_csvs,
    select_catalog_files,
)


def _parser() -> argparse.ArgumentParser:
    """Constrói os comandos públicos do utilitário."""
    parser = argparse.ArgumentParser(prog="fuel-intelligence")
    parser.add_argument(
        "--log-level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR")
    )
    commands = parser.add_subparsers(dest="command", required=True)

    download = commands.add_parser("download", help="descobre e baixa CSVs da ANP")
    download.add_argument("--start-year", type=int, required=True)
    download.add_argument("--end-year", type=int, required=True)
    download.add_argument(
        "--products", nargs="+", default=[], choices=("gasolina", "etanol", "diesel", "gnv", "glp")
    )
    download.add_argument("--max-files", type=int)
    download.add_argument("--dry-run", action="store_true")
    download.add_argument("--destination", type=Path, default=Path("data/raw"))
    download.add_argument("--manifest", type=Path, default=Path("data/manifest.json"))
    download.add_argument("--catalog-url", default=ANP_PAGE)

    prepare = commands.add_parser(
        "prepare", help="valida cabeçalhos e cria arquivos canônicos a partir de CSVs locais"
    )
    prepare.add_argument("--input-dir", type=Path, default=Path("data/raw/originals"))
    prepare.add_argument("--output-dir", type=Path, default=Path("data/raw"))

    validate = commands.add_parser("validate", help="valida a estrutura e os valores de um CSV")
    validate.add_argument("path", type=Path)
    return parser


def main() -> int:
    """Executa o comando selecionado e retorna um código de saída de shell."""
    parser = _parser()
    args = parser.parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s %(message)s")
    try:
        if args.command == "download":
            catalog = discover_catalog(args.catalog_url)
            selected = select_catalog_files(
                catalog, args.start_year, args.end_year, tuple(args.products), args.max_files
            )
            print(
                json.dumps(
                    [
                        item.__dict__
                        if hasattr(item, "__dict__")
                        else {
                            "url": item.url,
                            "label": item.label,
                            "year": item.year,
                            "products": item.products,
                        }
                        for item in selected
                    ],
                    ensure_ascii=False,
                    indent=2,
                )
            )
            records = download_files(
                selected, args.destination, args.manifest, dry_run=args.dry_run
            )
            if not args.dry_run:
                print(
                    json.dumps(
                        [
                            {
                                "url": record.url,
                                "local_path": record.local_path,
                                "sha256": record.sha256,
                                "size_bytes": record.size_bytes,
                                "fetched_at": record.fetched_at,
                            }
                            for record in records
                        ],
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            return 0
        if args.command == "prepare":
            prepared = prepare_csvs(args.input_dir, args.output_dir)
            print(json.dumps([str(path) for path in prepared], ensure_ascii=False, indent=2))
            return 0
        result = validate_csv(args.path)
        print(
            json.dumps(
                {
                    "source_file": args.path.name,
                    "accepted_count": result.accepted_count,
                    "rejected_count": result.rejected_count,
                    "rejected": [
                        {"row_number": row.row_number, "reason": row.reason}
                        for row in result.rejected
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if result.rejected_count == 0 else 2
    except (FuelIntelligenceError, OSError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
