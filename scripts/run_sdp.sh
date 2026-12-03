#!/usr/bin/env sh
set -eu

if [ -z "${FUEL_RAW_DIR:-}" ]; then
    poetry run fuel-intelligence prepare --input-dir examples/fixtures --output-dir data/fixture-staged
    export FUEL_RAW_DIR=data/fixture-staged
fi
export SPARK_LOCAL_IP="${SPARK_LOCAL_IP:-127.0.0.1}"
export SPARK_LOCAL_HOSTNAME="${SPARK_LOCAL_HOSTNAME:-localhost}"
spark-pipelines dry-run --spec pipelines/spark-pipeline.yml
spark-pipelines run --spec pipelines/spark-pipeline.yml
