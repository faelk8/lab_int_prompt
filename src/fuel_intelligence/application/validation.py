"""Validação de arquivos ANP sem persistir dados identificadores."""

from __future__ import annotations

import csv
from csv import Dialect
from pathlib import Path
from typing import TextIO

from fuel_intelligence.domain.errors import SchemaError
from fuel_intelligence.domain.models import NormalizationResult, RejectedRow
from fuel_intelligence.domain.normalization import normalize_record, resolve_columns


def _open_csv(path: Path) -> tuple[TextIO, Dialect]:
    """Abre CSV com detecção conservadora de encoding e separador."""
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            handle = path.open("r", encoding=encoding, newline="")
            sample = handle.read(8192)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=";,\t,")()
            except csv.Error:
                dialect = csv.excel()
                dialect.delimiter = ";" if sample.count(";") >= sample.count(",") else ","
            return handle, dialect
        except UnicodeDecodeError as exc:
            last_error = exc
    raise SchemaError(f"Não foi possível decodificar {path.name}: {last_error}")


def validate_csv(path: Path) -> NormalizationResult:
    """Normaliza as colunas analíticas e retorna somente motivos genéricos de rejeição."""
    handle, dialect = _open_csv(path)
    with handle:
        reader = csv.DictReader(handle, dialect=dialect)
        if not reader.fieldnames:
            raise SchemaError(f"Arquivo sem cabeçalho: {path.name}")
        mapping = resolve_columns(reader.fieldnames)
        accepted = []
        rejected = []
        for row_number, row in enumerate(reader, start=2):
            result = normalize_record(row, mapping, path.name, row_number)
            if isinstance(result, RejectedRow):
                rejected.append(result)
            else:
                accepted.append(result)
    return NormalizationResult(tuple(accepted), tuple(rejected))
