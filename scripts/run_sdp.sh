#!/usr/bin/env sh
set -eu
fuel_repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$fuel_repo"
if [ -z "${FUEL_RAW_DIR:-}" ]; then
    poetry run fuel-intelligence prepare --input-dir examples/fixtures --output-dir data/fixture-staged
    export FUEL_RAW_DIR="$fuel_repo/data/fixture-staged"
else
    FUEL_RAW_DIR=$(realpath "$FUEL_RAW_DIR")
    export FUEL_RAW_DIR
fi
fuel_venv=$(poetry env info --path)
export PATH="$fuel_venv/bin:$PATH"
export SPARK_LOCAL_IP="${SPARK_LOCAL_IP:-127.0.0.1}"
export SPARK_LOCAL_HOSTNAME="${SPARK_LOCAL_HOSTNAME:-localhost}"
fuel_run=$(mktemp -d /tmp/fuel-sdp.XXXXXX)
printf 'Resultados SDP em %s\n' "$fuel_run"
cd "$fuel_run"
spark-pipelines dry-run --spec "$fuel_repo/pipelines/spark-pipeline.yml"
spark-pipelines run --spec "$fuel_repo/pipelines/spark-pipeline.yml"
