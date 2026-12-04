# Componentes e fluxo

```mermaid
flowchart LR
    A["Catálogo ANP"] --> B["CLI e adapter HTTP"]
    B --> C["Originais, manifesto e CSV canônico"]
    C --> D["SDP Bronze"]
    D --> E["SDP Silver"]
    D --> F["Quarentena e qualidade"]
    E --> G["SDP Gold"]
    C --> H["Job PySpark com o mesmo SQL"]
    H --> I["CSV Gold"]
    I --> J["Dashboard Streamlit"]
```

O domínio concentra tipos, erros e normalização sem dependência de Spark.
A aplicação contém a validação de CSV. A infraestrutura implementa descoberta
HTTP, staging e consultas Spark. CLI, definições SDP e Streamlit são pontos de entrada.
O dashboard lê a exportação do job PySpark. As tabelas SDP persistidas são evidência
independente da execução declarativa.

A descoberta e o download ficam fora dos decorators. A ingestão aproveita
cache por URL e verificadores HTTP, e guarda originais versionados por hash.
O processamento Spark lê os arquivos canônicos apontados pelo índice de
versões ativas do manifesto. Uma revisão na mesma URL substitui o conjunto
ativo daquela URL e preserva os arquivos anteriores para auditoria.
A deduplicação usa hash da linha bruta, com escolha por
instante de ingestão e nome de arquivo. Ela cobre duplicatas exatas,
sem garantia de exactly-once entre download, staging e materialização.
Arquivos de URLs diferentes ainda podem cobrir a mesma observação com
valores distintos. A política de precedência entre essas fontes segue pendente.

Spark configura UTC para processamento. A coleta é uma data civil do CSV.
Chegadas atrasadas entram em um próximo lote. O fluxo não usa watermark nem
checkpoint de streaming. A execução local Spark precisa de Java e sockets locais.
O Compose limita o dashboard a 1 CPU e 1 GiB. A fixture e a amostra real validam
funcionalidade, sem um benchmark de capacidade.
