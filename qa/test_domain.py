"""Testes das regras de normalização sem acesso à rede ou Spark."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest

from fuel_intelligence.application.validation import validate_csv
from fuel_intelligence.domain.errors import SchemaError
from fuel_intelligence.domain.normalization import (
    normalize_header,
    parse_brazilian_decimal,
    parse_collection_date,
    resolve_columns,
)

FIXTURE = Path(__file__).parents[1] / "examples" / "fixtures" / "anp_prices_synthetic.csv"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("R$ 6,29", Decimal("6.29")), ("1.234,56", Decimal("1234.56")), ("5.125", Decimal("5.125"))],
)
def test_parse_brazilian_decimal_preserves_precision(value: str, expected: Decimal) -> None:
    """Interpreta decimais e milhares sem converter para ponto flutuante."""
    assert parse_brazilian_decimal(value) == expected


@pytest.mark.parametrize("value", ["", "0", "-2,00", "indisponível"])
def test_parse_brazilian_decimal_rejects_empty_nonpositive_and_invalid(value: str) -> None:
    """Não transforma preço ausente, zero ou negativo em observação válida."""
    with pytest.raises(InvalidOperation):
        parse_brazilian_decimal(value)


def test_parse_collection_date_accepts_documented_formats() -> None:
    """Aceita formatos brasileiro e ISO usados em arquivos históricos."""
    assert parse_collection_date("09/11/2026").isoformat() == "2026-11-09"
    assert parse_collection_date("2026-11-09").isoformat() == "2026-11-09"


def test_header_normalization_handles_accents_and_separator() -> None:
    """Reconhece cabeçalhos com acentos e variações de pontuação."""
    assert normalize_header("Região - Sigla") == "regiao sigla"
    assert "sale_price" in resolve_columns(
        [
            "Região - Sigla",
            "Estado - Sigla",
            "Município",
            "Produto",
            "Data da Coleta",
            "Valor de Venda",
            "Unidade de Medida",
        ]
    )


def test_resolve_columns_rejects_schema_drift() -> None:
    """Falha claramente quando falta uma coluna necessária ao contrato."""
    with pytest.raises(SchemaError, match="Colunas obrigatórias ausentes"):
        resolve_columns(["Estado", "Produto"])


def test_validate_synthetic_fixture_reports_valid_and_invalid_rows() -> None:
    """Valida fixture sintética offline e rejeita a linha malformada com motivo."""
    result = validate_csv(FIXTURE)
    assert result.accepted_count == 8
    assert result.rejected_count == 1
    assert "data inválida" in result.rejected[0].reason
    assert all(item.municipality == "Cidade Exemplo" for item in result.observations)


def test_normalized_observation_does_not_expose_raw_columns() -> None:
    """A camada de domínio contém somente campos analíticos permitidos."""
    observation = validate_csv(FIXTURE).observations[0].to_dict()
    assert "cnpj" not in observation
    assert "endereco" not in observation
    assert observation["sale_price_brl_per_unit"] == "6.20"


@pytest.mark.parametrize("value", ["5x,99", "1 2", "5,9,9", "1.23,45", "6R$", "NaN", "1e2"])
def test_decimal_rejects_malformed_input(value: str) -> None:
    """Rejeita toda a entrada malformada sem remover seus caracteres."""
    with pytest.raises(InvalidOperation):
        parse_brazilian_decimal(value)
