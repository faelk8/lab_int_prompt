# Fontes, inventário e licença

Consulta em 3 de dezembro de 2026.

- **Real.** [Catálogo da série histórica da ANP](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis).
  O [dicionário oficial](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/metadados-serie-historica-precos-combustiveis-1.pdf)
  descreve campos analíticos e de revenda.
- **Simulado.** `examples/fixtures/anp_prices_synthetic.csv`, nove linhas
  artificiais, uma inválida, dois produtos e um município fictício.
- **Derivado.** CSVs canônicos em `data/`, tabelas Spark em warehouse local
  e CSV Gold para consumo. Gold agrega sem CNPJ, endereço ou bairro.

| Recurso baixado | Bytes | SHA-256 |
| --- | ---: | --- |
| [Últimas quatro semanas](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/qus/ultimas-4-semanas-gasolina-etanol.csv) | 8049518 | `c5f5b2b6cb78b3def8273022bfe68fb6e9d7898e1f49565c6735bbaef4ea8306` |
| [Janeiro de 2025](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsan/2025/precos-gasolina-etanol-01.csv) | 7966791 | `3bea9fa0b582108a2b0171e601c1124f4a4571117fa25a3820215a53f05c5699` |

O manifesto local registra a URL selecionada, caminho, hash, volume e
data UTC, com validadores HTTP quando disponíveis. O recurso móvel muda de
conteúdo ao longo do tempo. O SHA acima identifica somente a cópia validada.
Há até três tentativas por arquivo com backoff exponencial e limites de
256 MiB por resposta e 512 MiB total extraído por ZIP.

A autorização específica para redistribuição dos arquivos e a licença do
código ainda precisam de confirmação. Mantenha originais e Bronze em
armazenamento local controlado. A exclusão de colunas do agregado não
equivale a uma garantia formal de anonimização.
