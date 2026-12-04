# ADR 0001 · SDP em lote

**Contexto.** A ANP publica pesquisas por arquivos e datas de coleta. O
laboratório precisa reproduzir o processamento sem serviço de streaming.

**Decisão.** Usar materialized views do Spark Declarative Pipelines para o
grafo batch e compartilhar SQL com um job PySpark de exportação.

**Alternativas.** Structured Streaming se aplica a uma fonte que entrega
eventos continuamente e exigiria gerir checkpoint e atraso. PySpark imperativo
permite controlar a execução e a exportação, mas deixa explícita a ordem das
etapas que o SDP calcula pelo grafo. Kafka adicionaria operação sem resolver
a periodicidade da fonte atual.

**Consequências.** O lote pode incluir coletas antigas e recalcula a Gold.
A atualização incremental HTTP e a materialização possuem garantias distintas.
**Validação.** Dry-run, fluxo completo e contagens persistidas da fixture.
**Issue.** [ATI-001 · Entrega do MVP](https://github.com/faelk8/lab_int_prompt/issues/1).
