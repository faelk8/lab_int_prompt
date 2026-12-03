"""Tipos de domínio para ingestão e normalização de preços."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True, slots=True)
class CatalogFile:
    """Arquivo CSV descoberto no catálogo público da ANP."""

    url: str
    label: str
    year: int | None
    products: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DownloadRecord:
    """Registro imutável de um arquivo local e sua origem."""

    url: str
    local_path: str
    sha256: str
    size_bytes: int
    fetched_at: str


@dataclass(frozen=True, slots=True)
class FuelObservation:
    """Preço normalizado de uma observação da pesquisa da ANP."""

    region: str
    state: str
    municipality: str
    product: str
    collection_date: date
    sale_price_brl_per_unit: Decimal
    unit: str
    source_file: str
    source_row_hash: str
    ingested_at: datetime
    schema_version: str = "1"

    def to_dict(self) -> dict[str, Any]:
        """Converta a observação em valores JSON compatíveis sem perder precisão decimal."""
        record = asdict(self)
        record["collection_date"] = self.collection_date.isoformat()
        record["sale_price_brl_per_unit"] = format(self.sale_price_brl_per_unit, "f")
        record["ingested_at"] = self.ingested_at.astimezone(UTC).isoformat()
        return record


@dataclass(frozen=True, slots=True)
class RejectedRow:
    """Linha recusada com número de linha e motivo sem reproduzir dados pessoais."""

    row_number: int
    reason: str


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    """Resultado da validação de um CSV de origem."""

    observations: tuple[FuelObservation, ...]
    rejected: tuple[RejectedRow, ...]

    @property
    def accepted_count(self) -> int:
        """Retorna a quantidade de linhas válidas."""
        return len(self.observations)

    @property
    def rejected_count(self) -> int:
        """Retorna a quantidade de linhas recusadas."""
        return len(self.rejected)
