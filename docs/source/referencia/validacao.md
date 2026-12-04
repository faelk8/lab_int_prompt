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

## Conclusão da implementação

As correções cobrem a versão ativa por URL, rejeição de dimensões obrigatórias
vazias, séries isoladas por unidade, validação integral do preço e preservação
do JSON Bronze. Os testes de preço incluem caracteres inválidos e milhares.
Os testes de ingestão incluem ZIP, revisão, redirecionamento, schema inválido,
retomada e escritores concorrentes.

A suíte completa com Spark habilitado passou em 34 testes. A cobertura medida
do pacote foi 83%, com 94% em normalização e 91% no adaptador ANP.
O painel oferece Gold semanal e mensal, percentis 10/90, variação persistida
e comparação de até seis localidades. Os testes analíticos verificam lacunas
de períodos e amostra insuficiente.

A fixture adicional de cem linhas está em `examples/demo/anp_demo.csv`.
Ela gerou 20 grupos semanais e oito mensais, sem rejeições nem duplicatas,
em 3,927 segundos de processamento local após iniciar Spark. Esse resultado
mede uma execução pequena e serve como baseline reproduzível.

## Limites operacionais

O SDP concluiu também com dois períodos históricos reais sem sobreposição: segundo semestre de 2024 em ZIP e janeiro de 2025 em CSV. A leitura dos Parquets persistidos encontrou 467.891 linhas na Bronze e Silver, zero grupos de quarentena, 52.005 grupos semanais e 12.357 mensais. O manifesto local registra URLs finais e SHA-256.

O workflow de CI está preparado localmente em `.github/workflows/ci.yml`.
A regra de exclusão solicitada para `.github` impede seu envio. As verificações
equivalentes foram executadas localmente. Os originais ANP permanecem locais.
O código tem direitos reservados, conforme decisão do titular em LICENSE.
Revisões da mesma URL substituem a contribuição anterior. Fontes de URLs
diferentes com períodos sobrepostos exigem seleção explícita para evitar
contar revisões conflitantes. Forecasting e streaming são extensões opcionais.
