"""Verificações analíticas de períodos e variações persistidas."""

import os
from datetime import date
from decimal import Decimal

import pytest
from pyspark.sql import SparkSession

from fuel_intelligence.infrastructure.spark_transformations import aggregate_gold


@pytest.mark.skipif(os.environ.get("FUEL_SPARK_TESTS") != "1", reason="requer Spark local")
def test_gold_monthly_and_weekly_variations() -> None:
    """Calcula percentis e impede comparar períodos ausentes ou amostra pequena."""
    spark = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    try:
        values = [
            ("SE", "SP", "Cidade Exemplo", "Gasolina", "R$/L", when, Decimal(price))
            for when, price, count in [
                (date(2026, 1, 5), "5.00", 5),
                (date(2026, 1, 12), "6.00", 5),
                (date(2026, 2, 2), "11.00", 5),
                (date(2026, 4, 6), "12.00", 5),
                (date(2026, 5, 4), "13.00", 1),
            ]
            for _ in range(count)
        ]
        spark.createDataFrame(
            values,
            "region string, state string, municipality string, product string, "
            "unit string, collection_date date, sale_price_brl_per_unit decimal(12,3)",
        ).createOrReplaceTempView("silver_prices")
        weekly = {
            row.period_start: row for row in aggregate_gold(spark).collect()
        }
        assert float(weekly[date(2026, 1, 12)].price_change_pct) == pytest.approx(20)
        assert weekly[date(2026, 2, 2)].price_change_pct is None
        monthly = {
            row.period_start: row for row in aggregate_gold(spark, "month").collect()
        }
        january = monthly[date(2026, 1, 1)]
        assert january.observation_count == 10
        assert january.mean_price_brl_per_unit == Decimal("5.5")
        assert january.p10_price_brl_per_unit == Decimal("5")
        assert january.p90_price_brl_per_unit == Decimal("6")
        assert float(monthly[date(2026, 2, 1)].price_change_pct) == pytest.approx(100)
        assert monthly[date(2026, 4, 1)].price_change_pct is None
        assert monthly[date(2026, 5, 1)].price_change_pct is None
    finally:
        spark.stop()
