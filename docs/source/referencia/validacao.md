# Evidências e critérios de conclusão

Auditoria de 3 de dezembro de 2026. Python 3.12, Java 21 e Spark 4.2.0.
Execute os comandos do [runbook](../guia/operacao.md) a partir da raiz.

| Verificação | Resultado |
| --- | --- |
| `make test lint typecheck` e `poetry check --lock` | 18 testes passaram. Ruff, mypy e lockfile aprovados. |
| `make validate-fixture` e `make prepare-fixture` | Oito linhas aceitas, uma rejeitada por data. |
| SDP `dry-run`, `run` e leitura de Parquet | 9 linhas Bronze, 8 Silver, 1 rejeição, 1 grupo no relatório por arquivo e 2 grupos Gold. |
| Replay com `unionByName` da Bronze consigo mesma | Gold idêntica à persistida, verificada com `exceptAll` nos dois sentidos. |
| Download e exportação de dois CSVs oficiais | Manifesto com SHA-256, preparação e 9.375 grupos Gold no job PySpark. |
| Streamlit com a Gold real | AppTest carregou o painel e aceitou seleção parcial do intervalo sem erro. |
| Docker Compose | Configuração conferida, imagem construída e healthcheck HTTP em container aprovado. |

Na semana de 1º de junho de 2026 da fixture, a soma de gasolina foi
R$ 31,20 por litro para cinco observações, média de R$ 6,24/L e mediana de
R$ 6,25/L. Para três observações de etanol, a média e a mediana foram
R$ 4,20/L. A última coleta de ambos foi em 5 de junho.
Esses valores são sintéticos.

Na revisão da PR #2, o caso de regressão substituiu uma observação sintética
de R$ 5,00 por R$ 7,00 na mesma URL. A Gold reprocessada manteve uma única
observação de R$ 7,00. O teste também verificou a rejeição de cada uma das
cinco dimensões obrigatórias vazias. No Streamlit, a seleção de unidade
isolou os valores e a variação semanal de cada série.

## O que falta para concluir a especificação

| Prioridade | Entrega | Evidência esperada |
| --- | --- | --- |
| Alta | Validar dois períodos históricos definidos e a variedade de formatos reais, inclusive ZIP | Manifesto em escopo, schema comparado e execução SDP sobre amostra real. Nesta auditoria, um dos dois CSVs era móvel e apenas o job PySpark processou os dados reais. |
| Alta | Confirmar termos de redistribuição e licença do código | Referência oficial e decisão registrada antes de publicação. |
| Alta | Completar os indicadores | Gold mensal, variação semanal/mensal em tabela, percentis adicionais e comparação simultânea de localidades. |
| Alta | Endurecer a regra de atualização | Registrar URL final após redirecionamento, validar schema drift, revisão/late data e interrupção e retomada. Definir chave para revisões da origem. |
| Média | Completar qualidade e operação | Fixture de 100 linhas, cobertura, regressão E2E automatizada, CI, métricas operacionais e baseline de capacidade. |
| Média | Completar apresentação e distribuição | Gravar demonstração. Restaurar acesso GitHub, criar Issue e revisar PR. |

Forecasting e streaming com Kafka são extensões opcionais. O pipeline batch
e o dashboard local compõem o MVP funcional validado.
