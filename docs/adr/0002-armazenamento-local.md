# ADR 0002 · Armazenamento local

**Contexto.** Dados brutos podem conter informações de revenda. O MVP precisa
de trilha de origem e execução em uma máquina.

**Decisão.** Preservar originais sob `data/` com SHA-256 e manifesto,
materializar as tabelas localmente e exportar somente CSV Gold para consumo.

**Alternativas.** Delta, Iceberg e armazenamento de objetos oferecem recursos
de catálogo e versionamento que exigem uma prova de compatibilidade separada.
Uma base compartilhada acrescentaria configuração e controle de acesso.

**Consequências.** O catálogo local em memória exige isolamento entre runs
que materializam o warehouse. Os arquivos de saída são derivados e regeneráveis.
**Validação.** Parquet SDP inspecionado e CSV Gold carregado em Streamlit.
**Issue.** [ATI-001 · Entrega do MVP](https://github.com/faelk8/lab_int_prompt/issues/1).
