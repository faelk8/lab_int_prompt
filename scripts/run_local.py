"""Executa as mesmas transformações Spark localmente para gerar Gold consumível."""

from __future__ import annotations

import os
from pathlib import Path

from pyspark.sql import SparkSession

from fuel_intelligence.infrastructure.spark_transformations import (
    aggregate_gold,
    normalize_silver,
    read_bronze,
)


def main() -> int:
    """Gera resultados Gold derivados sem modificar ou remover arquivos brutos."""
    raw_dir = os.environ.get("FUEL_RAW_DIR", "data/raw")
    output_dir = Path(os.environ.get("FUEL_GOLD_DIR", "data/dashboard/gold_prices"))
    delimiter = os.environ.get("FUEL_CSV_DELIMITER", ",")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    spark = (
        SparkSession.builder.master("local[2]")
        .appName("fuel-intelligence-local")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.warehouse.dir", "data/warehouse")
        .getOrCreate()
    )
    try:
        bronze = read_bronze(spark, raw_dir, delimiter)
        bronze.createOrReplaceTempView("bronze_prices")
        silver = normalize_silver(spark)
        silver.createOrReplaceTempView("silver_prices")
        gold = aggregate_gold(spark)
        gold.write.mode("overwrite").option("header", True).csv(str(output_dir))
        print(f"Gold gerado em {output_dir}; linhas agregadas: {gold.count()}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
