"""Regressão da publicação de revisões e dimensões obrigatórias em Spark."""

import os
from decimal import Decimal
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from fuel_intelligence.domain.models import CatalogFile
from fuel_intelligence.infrastructure import anp_catalog
from fuel_intelligence.infrastructure.spark_transformations import (
    aggregate_gold,
    normalize_silver,
    quarantine,
    read_bronze,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("FUEL_SPARK_TESTS") != "1",
    reason="requer Spark local com permissão de socket",
)


def test_gold_excludes_old_revisions_and_empty_dimensions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Só a versão ativa e as linhas com dimensões completas chegam à Gold."""
    source = CatalogFile("https://example.invalid/prices.csv", "preços", 2026, ())
    raw = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    header = "region;state;municipality;product;Data da Coleta;Valor de Venda;unit\n"
    payload = (header + "SE;SP;Cidade Exemplo;Gasolina;01/06/2026;5,00;R$/L\n").encode()
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    monkeypatch.setattr(anp_catalog, "_remote_metadata", lambda _url: {})
    anp_catalog.download_files([source], raw, manifest)

    rows = [
        "SE;SP;Cidade Exemplo;Gasolina;01/06/2026;7,00;R$/L",
        ";SP;Cidade Exemplo;Gasolina;01/06/2026;8,00;R$/L",
        "SE; ;Cidade Exemplo;Gasolina;01/06/2026;8,00;R$/L",
        "SE;SP;;Gasolina;01/06/2026;8,00;R$/L",
        "SE;SP;Cidade Exemplo;;01/06/2026;8,00;R$/L",
        "SE;SP;Cidade Exemplo;Gasolina;01/06/2026;8,00;\t",
    ]
    payload = (header + "\n".join(rows) + "\n").encode()
    anp_catalog.download_files([source], raw, manifest)

    spark = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    try:
        bronze = read_bronze(spark, str(raw))
        bronze.createOrReplaceTempView("bronze_prices")
        assert bronze.count() == 6
        normalize_silver(spark).createOrReplaceTempView("silver_prices")
        gold = aggregate_gold(spark).collect()
        assert len(gold) == 1
        assert gold[0].observation_count == 1
        assert gold[0].mean_price_brl_per_unit == Decimal("7.00")
        assert {row.reason: row.rejected_rows for row in quarantine(spark).collect()} == {
            f"campos vazios: {name}": 1
            for name in ("region", "state", "municipality", "product", "unit")
        }
    finally:
        spark.stop()


def test_bronze_preserves_json_and_quarantines_malformed_prices(tmp_path: Path) -> None:
    """Preserva aspas e quebras de linha e valida o preço inteiro em Spark."""
    import csv
    import json

    source = tmp_path / "source"
    source.mkdir()
    raw = tmp_path / "raw"
    rows = []
    for price in ("5x,99", "1 2", "5,9,9", "1.23,45", "6R$", "NaN", "1e2",
                  "R$ 6,29", "1.234,56", "5.125"):
        rows.append({
            "region": "SE", "state": "SP", "municipality": 'Cidade "Teste"\nSul',
            "product": "Gasolina", "collection date": "2026-06-01",
            "sale price": price, "unit": "R$/L", "nota": 'barra \\ e "aspas"',
        })
    with (source / "prices.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    anp_catalog.prepare_csvs(source, raw)
    spark = SparkSession.builder.master("local[2]").getOrCreate()
    try:
        bronze = read_bronze(spark, str(raw))
        assert [json.loads(row.source_payload_json) for row in bronze.collect()] == rows
        bronze.createOrReplaceTempView("bronze_prices")
        silver = normalize_silver(spark)
        assert sorted(row.sale_price_brl_per_unit for row in silver.collect()) == [
            Decimal("5.125"), Decimal("6.290"), Decimal("1234.560")
        ]
        assert sum(row.rejected_rows for row in quarantine(spark).collect()) == 7
    finally:
        spark.stop()
