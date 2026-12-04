<h1 align="center">Fuel Intelligence</h1>

<p align="center">Da pesquisa de preços da ANP a indicadores semanais e mensais por município, UF e combustível.</p>

Laboratório local de engenharia de dados com PySpark, Spark Declarative Pipelines e Streamlit. Explore como os preços observados variam ao longo do tempo e confira quantas coletas sustentam cada indicador. O painel apresenta médias, medianas, mínimos, máximos e a última data de coleta. Os valores descrevem a amostra histórica da pesquisa.

## Rode a demonstração local

**Requisitos:** Python 3.12, Java 21, Poetry e Make. Execute os comandos na raiz do repositório.

```bash
make install
make validate-fixture
make export-gold
make dashboard
```

Abra [localhost:8501](http://127.0.0.1:8501). Depois da instalação, a demonstração com a [fixture sintética](examples/fixtures/anp_prices_synthetic.csv) roda sem acessar a ANP. Ela contém nove linhas de uma cidade fictícia. O fluxo aceita oito, rejeita uma por data inválida e gera dois grupos semanais.

No painel, selecione **Gasolina Comum** para ver a média sintética de **R$ 6,24/L**, calculada sobre cinco observações. Para ver o grupo de etanol, habilite a opção de incluir amostras com menos de cinco observações.

O comando `make export-gold` grava o CSV em `data/dashboard/gold_prices`. Para servir esse resultado via Docker, encerre o Streamlit local e execute `docker compose up --build dashboard`. O container monta a saída Gold em somente leitura.

## Como os dados chegam ao painel

```mermaid
flowchart LR
    ANP["Catálogo da ANP"] --> CLI["CLI · manifesto e SHA-256"]
    CLI --> CSV["CSV canônico"]
    CSV --> B["Bronze · linhas e origem"]
    B --> S["Silver · validação e deduplicação"]
    B --> Q["Quarentena e qualidade"]
    S --> G["Gold · agregados semanais e mensais"]
    CSV --> J["Job PySpark · mesmas consultas SQL"]
    J --> C["CSV Gold"]
    C --> P["Painel Streamlit"]
```

A CLI descobre os arquivos no catálogo e prepara CSVs canônicos. O Spark Declarative Pipelines materializa as tabelas do lote. O job PySpark usa as mesmas consultas SQL para exportar o CSV consumido pelo dashboard. Os originais ficam em armazenamento local. A Gold contém agregados sem CNPJ, endereço ou bairro da revenda.

- **Executar o SDP:** siga o [runbook](docs/source/guia/operacao.md#pipeline-declarativa) para analisar o grafo com `dry-run` e materializar as tabelas em um diretório isolado.
- **Explorar dados reais:** comece com `make download-plan` para consultar a seleção de arquivos. O [runbook de ingestão](docs/source/guia/operacao.md#arquivos-reais) traz um exemplo limitado a dois arquivos e mostra como apontar o painel para a saída correspondente.

## Estado da entrega

| Verificação | Resultado observado |
| --- | --- |
| SDP com dados sintéticos | 9 linhas na Bronze, 8 na Silver, 1 rejeição e 2 grupos na Gold. Duplicar a entrada preservou a Gold. |
| Job PySpark com dados reais | CSV de janeiro de 2025 e ZIP do segundo semestre de 2024 verificados por SHA-256. O SDP gerou 52.005 grupos semanais e 12.357 mensais. |
| Painel e ambiente | Streamlit com Gold real, construção da imagem Docker e healthcheck HTTP validados. |
| Qualidade do código | 34 testes aprovados com Spark, cobertura de 83%. Ruff, mypy, lockfile e Sphinx conferidos. |

O painel oferece Gold semanal e mensal, percentis 10/90, variação entre períodos e comparação simultânea de até seis localidades. O código original tem todos os direitos reservados, conforme [LICENSE](LICENSE). Os dados oficiais permanecem locais e as demonstrações publicadas usam a fixture sintética. Consulte as [evidências e os critérios pendentes](docs/source/referencia/validacao.md) e o [inventário de fontes](docs/source/referencia/fontes.md).

Para repetir as verificações de código:

```bash
make test lint typecheck
poetry check --lock
```

## Documentação Sphinx

- [Guia de operação](docs/source/guia/operacao.md) com instalação, execução e recuperação.
- [Arquitetura](docs/source/arquitetura/fluxo.md) e [decisões registradas](docs/adr/README.md).
- [Contratos e indicadores](docs/source/referencia/contratos.md) com o grão das tabelas e as regras do painel.
- [Roteiro de demonstração](docs/source/editorial/demo.md) com sequência sugerida para apresentar o fluxo.

```bash
poetry run python -m pip install -r docs/requirements.txt
poetry run make -C docs html SPHINXOPTS="-E -a -W --keep-going"
```

Abra `docs/build/html/index.html`. Para editar com atualização automática, use `poetry run make -C docs live`.
