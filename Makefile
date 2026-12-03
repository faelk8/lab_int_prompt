.PHONY: install test lint typecheck download-plan download prepare-fixture validate-fixture sdp-dry-run sdp-run local-gold dashboard export-gold

install:
	poetry install

test:
	poetry run pytest

lint:
	poetry run ruff check src qa pipelines dashboard_app.py scripts

typecheck:
	poetry run mypy

download-plan:
	poetry run fuel-intelligence download --start-year 2025 --end-year 2026 --products gasolina etanol --dry-run

download:
	poetry run fuel-intelligence download --start-year 2025 --end-year 2026 --products gasolina etanol

validate-fixture:
	@set +e; PYTHONPATH=src poetry run fuel-intelligence validate examples/fixtures/anp_prices_synthetic.csv; result=$$?; test $$result -eq 2

prepare-fixture:
	PYTHONPATH=src poetry run fuel-intelligence prepare --input-dir examples/fixtures --output-dir data/fixture-staged

sdp-dry-run: prepare-fixture
	SPARK_LOCAL_IP=127.0.0.1 FUEL_RAW_DIR=$${FUEL_RAW_DIR:-data/fixture-staged} poetry run spark-pipelines dry-run --spec pipelines/spark-pipeline.yml

sdp-run:
	$(MAKE) prepare-fixture
	SPARK_LOCAL_IP=127.0.0.1 FUEL_RAW_DIR=$${FUEL_RAW_DIR:-data/fixture-staged} poetry run spark-pipelines run --spec pipelines/spark-pipeline.yml

local-gold:
	$(MAKE) prepare-fixture
	SPARK_LOCAL_IP=127.0.0.1 FUEL_RAW_DIR=$${FUEL_RAW_DIR:-data/fixture-staged} poetry run python scripts/run_local.py

export-gold: local-gold

dashboard:
	poetry run streamlit run dashboard_app.py --server.address=127.0.0.1
