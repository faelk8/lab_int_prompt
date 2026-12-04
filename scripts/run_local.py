"""Executa as mesmas transformações Spark localmente para gerar Gold consumível."""

from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from fuel_intelligence.infrastructure.spark_transformations import (
    aggregate_gold,
    normalize_silver,
    quarantine,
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
        started = time.monotonic()
        bronze = read_bronze(spark, raw_dir, delimiter)
        bronze.createOrReplaceTempView("bronze_prices")
        silver = normalize_silver(spark)
        silver.createOrReplaceTempView("silver_prices")
        gold = aggregate_gold(spark)
        gold.write.mode("overwrite").option("header", True).csv(str(output_dir))
        monthly_dir = Path(os.environ.get("FUEL_GOLD_MONTHLY_DIR", str(output_dir) + "_monthly"))
        monthly = aggregate_gold(spark, period="month")
        monthly.write.mode("overwrite").option("header", True).csv(str(monthly_dir))
        bronze_count = bronze.count()
        silver_count = silver.count()
        rejected = quarantine(spark).agg(F.sum("rejected_rows")).first()[0] or 0
        latest_date = silver.agg(F.max("collection_date")).first()[0]
        gold_count, monthly_count = gold.count(), monthly.count()
        elapsed = time.monotonic() - started
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "source_directory": raw_dir,
            "bronze_rows": bronze_count,
            "silver_rows": silver_count,
            "rejected_rows": rejected,
            "duplicate_rows": bronze_count - silver_count - rejected,
            "weekly_groups": gold_count,
            "monthly_groups": monthly_count,
            "elapsed_seconds": round(elapsed, 3),
            "rows_per_second": round(bronze_count / elapsed, 3),
            "last_collection_date": latest_date.isoformat() if latest_date else None,
        }
        report_path = Path(str(output_dir) + "_quality.json")
        temporary = report_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        temporary.replace(report_path)
        print(f"Gold gerado em {output_dir}; linhas agregadas: {gold_count}")
        print(f"Gold mensal gerado em {monthly_dir}; linhas agregadas: {monthly_count}")
        print(f"Relatório de qualidade e execução: {report_path}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
