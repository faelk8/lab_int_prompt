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

O código original tem todos os direitos reservados por escolha do titular,
conforme o arquivo LICENSE. Dependências continuam sujeitas às próprias licenças.

O rodapé da página oficial da ANP informa Creative Commons Atribuição-SemDerivações
3.0 Não Adaptada. Essa declaração cobre o conteúdo do site. Os originais baixados
permanecem locais, e as demonstrações publicadas usam dados sintéticos.
A permissão específica para redistribuir conjuntos transformados da ANP deve
ser esclarecida antes de distribuí-los. A consulta local e a atribuição à fonte
constituem o escopo desta entrega.

Fonte consultada em 4 de dezembro de 2026:
[ANP — série histórica](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis).

Em 4 de dezembro de 2026, o SDP processou também o [ZIP automotivo do segundo semestre de 2024](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsas/ca/ca-2024-02.zip), SHA-256 `63952c6786fe96289a643fdfbf4cf15e29264fb6a4c0be916a0708687aed71d4`, e o CSV de janeiro de 2025 acima. A execução produziu 467.891 linhas Silver e 52.005 grupos Gold semanais. Os originais continuam locais.
