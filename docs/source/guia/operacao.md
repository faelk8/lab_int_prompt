# Instalação e runbook

Na raiz do projeto, use Ubuntu, Python 3.12, Java 21 e Poetry. A validação
local usou Python 3.12 e PySpark 4.2.0. Docker Compose é opcional
para servir o dashboard.

```bash
make install
make test lint typecheck
make validate-fixture
make export-gold
make dashboard
```

Abra http://127.0.0.1:8501. A validação da fixture espera uma rejeição.
O job PySpark grava CSVs em `data/dashboard/gold_prices` e substitui os
resultados derivados desse destino. Para usar Docker, encerre o servidor
local e execute `docker compose up --build dashboard`. Para encerrar o
container, use `docker compose stop dashboard`. O volume de dados é somente leitura.

## Pipeline declarativa

Use um diretório de trabalho novo para cada execução local da pipeline.
O catálogo em memória perde as definições ao sair e o warehouse local pode
reter Parquets. Um diretório novo evita a colisão `LOCATION_ALREADY_EXISTS`
e preserva as evidências anteriores.

```bash
make prepare-fixture
fuel_repo="$PWD"
fuel_venv="$(poetry env info --path)"
fuel_run="$(mktemp -d /tmp/fuel-sdp.XXXXXX)"
(
  cd "$fuel_run"
  export PATH="$fuel_venv/bin:$PATH"
  export FUEL_RAW_DIR="$fuel_repo/data/fixture-staged"
  export SPARK_LOCAL_IP=127.0.0.1
  export SPARK_LOCAL_HOSTNAME=localhost
  spark-pipelines dry-run --spec "$fuel_repo/pipelines/spark-pipeline.yml"
  spark-pipelines run --spec "$fuel_repo/pipelines/spark-pipeline.yml"
)
```

O `dry-run` analisa o grafo. O `run` materializa tabelas em
`$fuel_run/spark-warehouse`. Para o dashboard, use `make export-gold`,
que executa as mesmas transformações SQL no job PySpark.

## Arquivos reais

Execute o comando primeiro com `--dry-run` para inspecionar a seleção.
Links sem ano identificado são excluídos do filtro histórico.
O filtro de produtos escolhe arquivos e um arquivo pode conter mais de um produto.

```bash
poetry run fuel-intelligence download --start-year 2025 --end-year 2025 \
  --products gasolina etanol --max-files 2 \
  --destination data/audit/raw --manifest data/audit/manifest.json
FUEL_RAW_DIR=data/audit/raw FUEL_GOLD_DIR=data/audit/gold-real \
  poetry run python scripts/run_local.py
FUEL_GOLD_CSV=data/audit/gold-real make dashboard
```

O download grava `_active_files.json` no destino com os CSVs das versões
ativas do manifesto. Spark usa essa seleção mesmo quando há arquivos
canônicos de revisões anteriores na pasta. Para migrar uma pasta criada
antes desse índice, repita o download com o mesmo destino e manifesto.
Use um diretório separado para lotes preparados manualmente.

| Configuração | Função |
| --- | --- |
| `FUEL_RAW_DIR` | Diretório de CSVs canônicos para Spark |
| `FUEL_CSV_DELIMITER` | Delimitador canônico, vírgula por padrão |
| `FUEL_GOLD_DIR` | Destino do CSV exportado |
| `FUEL_GOLD_CSV` | CSV ou diretório de partes lido pelo Streamlit |

Para validar a seleção da revisão ativa e a quarentena no Spark local:

```bash
SPARK_LOCAL_IP=127.0.0.1 FUEL_SPARK_TESTS=1 poetry run pytest -q
```

## Falhas e recuperação

- Para `JAVA_GATEWAY_EXITED`, confira Java 21 e permissão de socket local.
- Para erro de cabeçalho, execute `fuel-intelligence validate` no original e
  `fuel-intelligence prepare --input-dir ... --output-dir ...` em um destino novo.
- Para erro de catálogo ou HTTP, confira a URL oficial, repita com o mesmo
  manifesto e compare os hashes. O cache preserva versões anteriores.
- Para amostra insuficiente, ajuste os filtros ou habilite a opção com aviso.
  A data exibida é a última coleta do grupo selecionado.
- Preserve os originais e o manifesto para auditoria. Para repetir a análise,
  prefira destinos novos e mantenha arquivos reais e sintéticos separados.

## Resultados e diagnóstico operacional

O job gera a Gold semanal no destino escolhido, a Gold mensal com sufixo
`_monthly` e um relatório `_quality.json`. O relatório informa duração,
linhas por segundo, aceites, rejeições, duplicatas e última coleta.
Essas métricas descrevem a execução local realizada.

Use `make sdp-run` para criar um warehouse isolado em cada execução.
O comando imprime o diretório para inspeção. Use `make coverage` para
executar os testes, incluindo Spark, e medir cobertura.

O workflow `.github/workflows/ci.yml` foi preparado localmente.
A regra de exclusão do repositório impede seu rastreamento, portanto os
checks são executados localmente antes da revisão de integração.
