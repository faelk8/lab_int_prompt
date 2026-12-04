# Contratos e indicadores

| Tabela | Grão e campos | Tratamento |
| --- | --- | --- |
| Bronze | Linha canônica, arquivo, hash da linha, schema, JSON de origem e instante de ingestão | Local e restrita. Pode conter identificadores. |
| Silver | Hash de linha, região, UF, município, produto, data, preço decimal, unidade e linhagem | Rejeita dimensões obrigatórias vazias, data inválida e preço inválido. Deduplica hashes. |
| Quarentena | Arquivo, motivo de rejeição e contagem | Lista as dimensões vazias primeiro. Em seguida, verifica data e preço. |
| Qualidade | Arquivo e total de linhas de origem | Use com a quarentena para auditar volume e rejeições. |
| Gold | Região, UF, município, produto, unidade e início da semana ou do mês da coleta | Média simples, mediana e percentis 10/90 aproximados, mínimo, máximo, desvio padrão populacional, n e última coleta. Variação persistida entre períodos consecutivos com pelo menos cinco observações em cada período. |

A entrada Spark é CSV UTF-8 com cabeçalho canônico e data ISO. O staging
identifica aliases e delimitadores da origem, aceita UTF-8 e CP1252 e guarda
o JSON original. Preço de compra, quando presente na origem, permanece nesse JSON.
A Silver usa `DECIMAL(12,3)`; preço vazio, inválido ou não positivo é rejeitado.
Ausência de amostra aparece como ausência de grupo na Gold.

A seleção de unidade isola as métricas, o gráfico e a tabela do painel.
A comparação exige dois períodos consecutivos (semanas ou meses)
elegíveis, com variação `100 × (média atual / média anterior − 1)`.
O filtro padrão exige cinco observações por grupo. O gráfico é histórico
e a média tem o mesmo peso para cada linha da amostra. A tabela mensal e o seletor de agregação permitem acompanhar meses. O painel compara até seis localidades com a mesma unidade e produto.

Preços são aceitos somente quando o valor inteiro corresponde ao formato monetário. Caracteres como letras no número geram rejeição. O leitor CSV da Bronze usa aspas duplicadas e suporta campos multilinha para preservar o JSON original.
