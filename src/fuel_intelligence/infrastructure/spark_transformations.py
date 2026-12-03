"""Consultas Spark compartilhadas pelo SDP e pelo executor local."""

from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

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

_PRICE_SQL = """
CASE
  WHEN regexp_replace(sale_price, '[^0-9,.-]', '') RLIKE '^\\d{1,3}(\\.\\d{3})+,\\d+$'
  THEN regexp_replace(
    regexp_replace(sale_price, '[^0-9,.-]', ''), '\\.', ''
  )
  ELSE regexp_replace(sale_price, '[^0-9,.-]', '')
END
"""


def read_bronze(spark: SparkSession, raw_dir: str, delimiter: str = ",") -> DataFrame:
    """Lê CSVs canônicos e acrescenta instante de ingestão em UTC."""
    return (
        spark.read.schema(CANONICAL_SCHEMA)
        .format("csv")
        .option("header", True)
        .option("sep", delimiter)
        .option("encoding", "UTF-8")
        .option("mode", "PERMISSIVE")
        .option("enforceSchema", False)
        .load(raw_dir)
        .withColumn("ingested_at", F.current_timestamp())
    )


def normalize_silver(spark: SparkSession) -> DataFrame:
    """Normaliza os campos e elimina linhas inválidas e reprocessamentos exatos."""
    return spark.sql(
        f"""
        WITH parsed AS (
          SELECT
            upper(trim(region)) AS region,
            upper(trim(state)) AS state,
            trim(municipality) AS municipality,
            trim(product) AS product,
            try_to_timestamp(collection_date, 'yyyy-MM-dd') AS collection_timestamp,
            trim(unit) AS unit,
            source_file,
            source_row_hash,
            ingested_at,
            schema_version,
            try_cast(
              regexp_replace({_PRICE_SQL}, ',', '.') AS DECIMAL(12, 3)
            ) AS sale_price_brl_per_unit
          FROM bronze_prices
        ),
        ranked AS (
          SELECT
            *,
            row_number() OVER (
              PARTITION BY source_row_hash ORDER BY ingested_at, source_file
            ) AS _duplicate_rank
          FROM parsed
        )
        SELECT
          region,
          state,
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
        WHERE collection_timestamp IS NOT NULL
          AND sale_price_brl_per_unit > 0
          AND municipality IS NOT NULL
          AND length(municipality) > 0
          AND _duplicate_rank = 1
        """
    )


def quarantine(spark: SparkSession) -> DataFrame:
    """Conta rejeições por arquivo e motivo sem incluir conteúdo identificador."""
    return spark.sql(
        f"""
        WITH parsed AS (
          SELECT
            source_file,
            try_to_timestamp(collection_date, 'yyyy-MM-dd') AS parsed_date,
            try_cast(regexp_replace({_PRICE_SQL}, ',', '.') AS DECIMAL(12, 3)) AS parsed_price,
            municipality
          FROM bronze_prices
        )
        SELECT
          source_file,
          CASE
            WHEN parsed_date IS NULL THEN 'data inválida'
            WHEN parsed_price IS NULL OR parsed_price <= 0 THEN 'preço ausente ou inválido'
            ELSE 'município ausente'
          END AS reason,
          count(*) AS rejected_rows
        FROM parsed
        WHERE parsed_date IS NULL
          OR parsed_price IS NULL
          OR parsed_price <= 0
          OR municipality IS NULL
          OR length(trim(municipality)) = 0
        GROUP BY source_file, reason
        """
    )


def aggregate_gold(spark: SparkSession) -> DataFrame:
    """Calcula indicadores semanais e mantém unidade e tamanho da amostra."""
    return spark.sql(
        """
        WITH weekly AS (
          SELECT
            region,
            state,
            municipality,
            product,
            unit,
            date_sub(
              collection_date,
              pmod(dayofweek(collection_date) + 5, 7)
            ) AS period_start,
            sale_price_brl_per_unit,
            collection_date
          FROM silver_prices
        )
        SELECT
          region,
          state,
          municipality,
          product,
          unit,
          period_start,
          avg(sale_price_brl_per_unit) AS mean_price_brl_per_unit,
          percentile_approx(sale_price_brl_per_unit, 0.5, 10000)
            AS median_price_brl_per_unit,
          min(sale_price_brl_per_unit) AS min_price_brl_per_unit,
          max(sale_price_brl_per_unit) AS max_price_brl_per_unit,
          stddev_pop(sale_price_brl_per_unit) AS stddev_price_brl_per_unit,
          count(*) AS observation_count,
          max(collection_date) AS last_collection_date
        FROM weekly
        GROUP BY region, state, municipality, product, unit, period_start
        """
    )
