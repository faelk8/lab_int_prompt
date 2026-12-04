"""Definições declarativas do fluxo Bronze -> Silver -> Gold."""

from __future__ import annotations

# O runtime SDP injeta este nome no módulo durante planejamento e execução.
# ruff: noqa: F821
import os

from pyspark import pipelines as dp
from pyspark.sql import DataFrame, SparkSession

from fuel_intelligence.infrastructure.spark_transformations import (
    aggregate_gold,
    normalize_silver,
    quarantine,
    read_bronze,
)

spark: SparkSession  # Injetado pelo runtime SDP desde PySpark 4.2.
RAW_DIR = os.environ.get("FUEL_RAW_DIR", "data/raw")
CSV_DELIMITER = os.environ.get("FUEL_CSV_DELIMITER", ",")


@dp.materialized_view(comment="Bronze local com linhagem; pode conter dados identificadores.")
def bronze_prices() -> DataFrame:
    """Lê CSVs locais e acrescenta origem, instante de ingestão e hash de linha."""
    return read_bronze(spark, RAW_DIR, CSV_DELIMITER)


@dp.materialized_view(comment="Campos analíticos normalizados, sem identificadores ou endereços.")
def silver_prices() -> DataFrame:
    """Normaliza colunas, datas e valores e remove reprocessamentos exatos."""
    return normalize_silver(spark)


@dp.materialized_view(comment="Contagem de linhas inválidas sem reproduzir valores brutos.")
def quarantined_rows() -> DataFrame:
    """Agrupa rejeições por arquivo e motivo sem projetar conteúdo identificador."""
    return quarantine(spark)


@dp.materialized_view(comment="Gold agregado sem campos da revenda.")
def gold_prices() -> DataFrame:
    """Calcula estatísticas semanais e preserva o tamanho amostral explícito."""
    return aggregate_gold(spark)


@dp.materialized_view(comment="Gold mensal com percentis e variação entre meses.")
def gold_monthly_prices() -> DataFrame:
    """Calcula estatísticas mensais por localidade, produto e unidade."""
    return aggregate_gold(spark, period="month")


@dp.materialized_view(comment="Resumo de quantidade de linhas recebidas por arquivo.")
def data_quality_report() -> DataFrame:
    """Publica contagem de linhas por arquivo sem incluir dados da revenda."""
    return spark.sql(
        "SELECT source_file, count(*) AS source_rows "
        "FROM bronze_prices GROUP BY source_file"
    )
