"""Consultas Spark compartilhadas pelo SDP e pelo executor local."""

from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

from fuel_intelligence.domain.normalization import PRICE_PATTERN, REQUIRED_DIMENSIONS
from fuel_intelligence.infrastructure.anp_catalog import active_csv_paths

CANONICAL_SCHEMA = StructType(
    [
        StructField("region", StringType(), True),
        StructField("state", StringType(), True),
        StructField("municipality", StringType(), True),
        StructField("product", StringType(), True),
        StructField("collection_date", StringType(), True),
        StructField("sale_price", StringType(), True),
        StructField("unit", StringType(), True),
        StructField("source_file", StringType(), True),
        StructField("source_row_hash", StringType(), True),
        StructField("schema_version", StringType(), True),
        StructField("source_payload_json", StringType(), True),
    ]
)

_CLEAN_PRICE_SQL = r"regexp_replace(sale_price, r'(?U)^\s*(?:R[$]\s*)?|\s+$', '')"
_PRICE_SQL = rf"""
CASE WHEN {_CLEAN_PRICE_SQL} RLIKE r'\A{PRICE_PATTERN}\z'
  THEN CASE WHEN instr({_CLEAN_PRICE_SQL}, ',') > 0
    THEN replace(replace({_CLEAN_PRICE_SQL}, '.', ''), ',', '.')
    ELSE {_CLEAN_PRICE_SQL}
  END
END
"""

_DIMENSION_SQL = ",\n".join(
    rf"nullif(regexp_replace({field}, r'(?U)^\s+|\s+$', ''), '') AS {field}"
    for field in REQUIRED_DIMENSIONS
)
_MISSING_DIMENSIONS_SQL = ", ".join(
    f"CASE WHEN {field} IS NULL THEN '{field}' END" for field in REQUIRED_DIMENSIONS
)
_CLASSIFIED_SQL = f"""
    WITH parsed AS (
      SELECT
        {_DIMENSION_SQL},
        try_to_timestamp(collection_date, 'yyyy-MM-dd') AS collection_timestamp,
        try_cast(regexp_replace({_PRICE_SQL}, ',', '.') AS DECIMAL(12, 3))
          AS sale_price_brl_per_unit,
        source_file, source_row_hash, ingested_at, schema_version
      FROM bronze_prices
    ),
    classified AS (
      SELECT *,
        CASE
          WHEN concat_ws(', ', {_MISSING_DIMENSIONS_SQL}) <> ''
            THEN concat('campos vazios: ', concat_ws(', ', {_MISSING_DIMENSIONS_SQL}))
          WHEN collection_timestamp IS NULL THEN 'data inválida'
          WHEN sale_price_brl_per_unit IS NULL OR sale_price_brl_per_unit <= 0
            THEN 'preço ausente ou inválido'
        END AS reason
      FROM parsed
    )
"""


def read_bronze(spark: SparkSession, raw_dir: str, delimiter: str = ",") -> DataFrame:
    """Lê CSVs canônicos e acrescenta instante de ingestão em UTC."""
    return (
        spark.read.schema(CANONICAL_SCHEMA)
        .format("csv")
        .option("header", True)
        .option("escape", '"')
        .option("multiLine", True)
        .option("sep", delimiter)
        .option("encoding", "UTF-8")
        .option("mode", "PERMISSIVE")
        .option("enforceSchema", False)
        .load(active_csv_paths(raw_dir))
        .withColumn("ingested_at", F.current_timestamp())
    )


def normalize_silver(spark: SparkSession) -> DataFrame:
    """Normaliza os campos e elimina linhas inválidas e reprocessamentos exatos."""
    return spark.sql(
        f"""
        {_CLASSIFIED_SQL},
        ranked AS (
          SELECT
            *,
            row_number() OVER (
              PARTITION BY source_row_hash ORDER BY ingested_at, source_file
            ) AS _duplicate_rank
          FROM classified
          WHERE reason IS NULL
        )
        SELECT
          upper(region) AS region,
          upper(state) AS state,
          municipality,
          product,
          CAST(collection_timestamp AS DATE) AS collection_date,
          sale_price_brl_per_unit,
          unit,
          source_file,
          source_row_hash,
          ingested_at,
          schema_version
        FROM ranked
        WHERE _duplicate_rank = 1
        """
    )


def quarantine(spark: SparkSession) -> DataFrame:
    """Conta rejeições por arquivo e motivo sem incluir conteúdo identificador."""
    return spark.sql(
        f"""
        {_CLASSIFIED_SQL}
        SELECT source_file, reason, count(*) AS rejected_rows
        FROM classified
        WHERE reason IS NOT NULL
        GROUP BY source_file, reason
        """
    )


def aggregate_gold(spark: SparkSession, period: str = "week") -> DataFrame:
    """Calcula estatísticas e variação entre períodos consecutivos comparáveis.

    :param spark: Sessão com a view silver_prices registrada.
    :param period: week para semanas ou month para meses.
    :return: Agregados por localidade, produto, unidade e período.
    """
    if period not in {"week", "month"}:
        raise ValueError("period deve ser week ou month")
    previous_period = (
        "date_sub(period_start, 7)" if period == "week" else "add_months(period_start, -1)"
    )
    return spark.sql(
        f"""
        WITH periods AS (
          SELECT
            region, state, municipality, product, unit,
            CAST(date_trunc('{period}', collection_date) AS DATE) AS period_start,
            sale_price_brl_per_unit, collection_date
          FROM silver_prices
        ),
        aggregated AS (
          SELECT
            region, state, municipality, product, unit, period_start,
            avg(sale_price_brl_per_unit) AS mean_price_brl_per_unit,
            percentile_approx(sale_price_brl_per_unit, 0.5, 10000)
              AS median_price_brl_per_unit,
            percentile_approx(sale_price_brl_per_unit, 0.1, 10000)
              AS p10_price_brl_per_unit,
            percentile_approx(sale_price_brl_per_unit, 0.9, 10000)
              AS p90_price_brl_per_unit,
            min(sale_price_brl_per_unit) AS min_price_brl_per_unit,
            max(sale_price_brl_per_unit) AS max_price_brl_per_unit,
            stddev_pop(sale_price_brl_per_unit) AS stddev_price_brl_per_unit,
            count(*) AS observation_count,
            max(collection_date) AS last_collection_date
          FROM periods
          GROUP BY region, state, municipality, product, unit, period_start
        ),
        compared AS (
          SELECT *,
            lag(period_start) OVER series AS previous_period_start,
            lag(mean_price_brl_per_unit) OVER series AS previous_mean_price,
            lag(observation_count) OVER series AS previous_observation_count
          FROM aggregated
          WINDOW series AS (
            PARTITION BY region, state, municipality, product, unit ORDER BY period_start
          )
        )
        SELECT *, '{period}' AS period_granularity,
          CASE
            WHEN previous_period_start = {previous_period}
              AND observation_count >= 5 AND previous_observation_count >= 5
              AND previous_mean_price > 0
            THEN 100 * (mean_price_brl_per_unit / previous_mean_price - 1)
          END AS price_change_pct
        FROM compared
        """
    )
