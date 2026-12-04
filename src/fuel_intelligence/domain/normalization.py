"""Regras puras para reconhecer e normalizar colunas publicadas pela ANP."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from fuel_intelligence.domain.errors import SchemaError
from fuel_intelligence.domain.models import FuelObservation, RejectedRow

SCHEMA_VERSION = "1"
REQUIRED_DIMENSIONS = ("region", "state", "municipality", "product", "unit")
PRICE_PATTERN = r"-?(?:[0-9]+(?:[.,][0-9]+)?|[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]+)"
ALIASES: dict[str, tuple[str, ...]] = {
    "region": ("regiao - sigla", "regiao", "region"),
    "state": ("estado - sigla", "estado", "uf", "state"),
    "municipality": ("municipio", "municipality", "cidade"),
    "product": ("produto", "combustivel", "product"),
    "collection_date": ("data da coleta", "data coleta", "collection date"),
    "sale_price": ("valor de venda", "preco de venda", "sale price"),
    "unit": ("unidade de medida", "unidade", "unit"),
}


def normalize_header(value: str) -> str:
    """Normaliza um cabeçalho para comparação tolerante a acentos e pontuação."""
    decomposed = unicodedata.normalize("NFKD", value.strip().lower())
    ascii_value = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", ascii_value).strip()


def resolve_columns(headers: Sequence[str]) -> dict[str, str]:
    """Mapeia os cabeçalhos disponíveis para os campos de domínio necessários."""
    normalized = {normalize_header(header): header for header in headers}
    mapping: dict[str, str] = {}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            source = normalized.get(normalize_header(alias))
            if source is not None:
                mapping[field] = source
                break
    missing = sorted(set(ALIASES) - set(mapping))
    if missing:
        raise SchemaError(f"Colunas obrigatórias ausentes: {', '.join(missing)}")
    return mapping


def parse_brazilian_decimal(value: str) -> Decimal:
    """Interpreta preço brasileiro como Decimal sem arredondamento intermediário."""
    cleaned = value.strip().removeprefix("R$").strip()
    if re.fullmatch(PRICE_PATTERN, cleaned) is None:
        raise InvalidOperation("valor monetário inválido")
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as exc:
        raise InvalidOperation("valor monetário inválido") from exc
    if not parsed.is_finite():
        raise InvalidOperation("preço não finito")
    if parsed == 0:
        raise InvalidOperation("preço zero")
    if parsed < 0:
        raise InvalidOperation("preço negativo")
    return parsed


def parse_collection_date(value: str) -> date:
    """Interpreta datas nos formatos observados nos arquivos públicos da ANP."""
    candidate = value.strip()
    for pattern in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(candidate, pattern).date()
        except ValueError:
            continue
    raise ValueError("data inválida ou em formato não reconhecido")


def normalize_record(
    row: Mapping[str, str | None],
    mapping: Mapping[str, str],
    source_file: str,
    row_number: int,
) -> FuelObservation | RejectedRow:
    """Normaliza uma linha sem manter CNPJ, endereço, bairro ou bandeira."""
    values = {field: (row.get(source) or "").strip() for field, source in mapping.items()}
    missing = [
        field
        for field in REQUIRED_DIMENSIONS
        if not values[field]
    ]
    if missing:
        return RejectedRow(row_number, f"campos vazios: {', '.join(missing)}")
    try:
        collection_date = parse_collection_date(values["collection_date"])
        sale_price = parse_brazilian_decimal(values["sale_price"])
    except (ValueError, InvalidOperation) as exc:
        return RejectedRow(row_number, str(exc))

    safe_source = source_file.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    canonical = json.dumps(dict(row), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    row_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return FuelObservation(
        region=values["region"].upper(),
        state=values["state"].upper(),
        municipality=values["municipality"].strip(),
        product=values["product"].strip(),
        collection_date=collection_date,
        sale_price_brl_per_unit=sale_price,
        unit=values["unit"].strip(),
        source_file=safe_source,
        source_row_hash=row_hash,
        ingested_at=datetime.now(UTC),
        schema_version=SCHEMA_VERSION,
    )
