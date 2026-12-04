# Roteiro de estudo e demonstração

1. **Fonte.** Abra o catálogo da ANP e compare o manifesto com os arquivos
   locais. Observe a diferença entre data de coleta e data do download.
2. **Qualidade.** Execute `make validate-fixture` e localize a rejeição por
   data. Use uma cópia sintética em um diretório temporário ao simular schema drift.
3. **Spark.** Rode o dry-run e o processamento real. Confira as contagens
   Bronze, Silver, quarentena e Gold. Compare com a exportação imperativa do CSV.
4. **Análise.** Na fixture, calcule a média dos cinco preços de gasolina.
   Na interface, observe o que muda ao incluir as três observações de etanol.
5. **Publicação técnica.** Confira origem, licença, limitações de amostragem,
   ausência de campos da revenda na Gold e conteúdo dos artefatos de demonstração.

Tempo de evento é a data de coleta. Tempo de processamento é a ingestão.
Uma nova publicação pode completar semanas passadas. Reprocesse o lote com os
arquivos autorizados e compare as chaves e os totais. A deduplicação exata não
resolve correções que alteram os valores da linha.

**Perguntas de revisão.** O que um dry-run comprova? Por que a contagem de
observações acompanha a média? Em que situação a chegada de uma revisão muda
a Gold? Por que comparar produtos com unidades distintas é inadequado?
