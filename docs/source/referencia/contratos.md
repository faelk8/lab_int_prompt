# Contratos e indicadores

| Tabela | Grão e campos | Tratamento |
| --- | --- | --- |
| Bronze | Linha canônica, arquivo, hash da linha, schema, JSON de origem e instante de ingestão | Local e restrita. Pode conter identificadores. |
| Silver | Hash de linha, região, UF, município, produto, data, preço decimal, unidade e linhagem | Rejeita data ou preço inválido e município vazio. Deduplica hashes. |
| Quarentena | Arquivo, motivo de rejeição e contagem | Data inválida tem precedência sobre preço ou município. |
| Qualidade | Arquivo e total de linhas de origem | Use com a quarentena para auditar volume e rejeições. |
| Gold | Região, UF, município, produto, unidade e segunda-feira da coleta | Média simples, mediana aproximada, mínimo, máximo, desvio padrão populacional, n e última coleta. |

A entrada Spark é CSV UTF-8 com cabeçalho canônico e data ISO. O staging
identifica aliases e delimitadores da origem, aceita UTF-8 e CP1252 e guarda
o JSON original. Preço de compra, quando presente na origem, permanece nesse JSON.
A Silver usa `DECIMAL(12,3)`; preço vazio, inválido ou não positivo é rejeitado.
Ausência de amostra aparece como ausência de grupo na Gold.

A comparação do painel exige a mesma unidade e duas semanas consecutivas
elegíveis, com variação `100 × (média atual / média anterior − 1)`.
O filtro padrão exige cinco observações por grupo. O gráfico é histórico
e a média tem o mesmo peso para cada linha da amostra. Comparação entre
municípios é feita pela troca de filtros. Variação mensal, percentis adicionais
e comparação lado a lado permanecem pendentes.
