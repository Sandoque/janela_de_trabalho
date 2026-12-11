# Spec da Etapa 2 — Transformação Silver

## Contexto

Transformar capturas Bronze em série horária Delta com qualidade, proveniência e isolamento por captura. A [transformação Spark](../notebooks/03_silver.py) usa a [chave compartilhada](../notebooks/consultas.py).

## 1. Contrato de `silver.precipitacao_horaria`

**Grão e chave lógica.** Uma linha por `(captura_id, fonte, local_id, modelo, rodada_utc, hora_valida_utc)`. A checagem de duplicatas ocorre sobre as linhas geradas para o MERGE.

| Campos | Tipo | Nulos e significado |
| --- | --- | --- |
| `captura_id`, `fonte`, `local_id`, `modelo` | `STRING` | Obrigatórios. Preservam a origem da série |
| `rodada_utc`, `hora_valida_utc` | `TIMESTAMP` | Hora válida obrigatória, em UTC. Rodada nula para ERA5 |
| `precipitacao_mm` | `DECIMAL(12,3)` | Acumulado da hora anterior. Nulo se a qualidade da hora for diferente de `OK` |
| `qualidade` | `STRING` | Obrigatória. `OK`, `AUSENTE` ou `INVALIDA` |
| `latitude_grade`, `longitude_grade` | `DOUBLE` | Coordenadas vindas da resposta. Colunas aceitam nulo |
| `coletado_em`, `arquivo` | `TIMESTAMP`, `STRING` | Obrigatórios. Versão da coleta em UTC e caminho registrado pela Bronze |

## 2. Validação e normalização

1. Selecionar a captura, o local e os pedidos planejados. Conferir unicidade e quantidade de pedidos, fonte, modelo, rodada, timestamp de coleta, hash e grade horária UTC em milímetros.
2. Expandir timestamps e precipitação em pares. Valor nulo vira `AUSENTE`. NaN, chuva negativa ou falha na conversão para `DECIMAL(12,3)` vira `INVALIDA`. Os demais valores ficam `OK`.
3. Bloquear a gravação se houver captura incompatível, pedido ausente ou duplicado dentro do recorte, duplicidade de chave horária ou divergência na quantidade de horas por fonte.

O bloco `qualidade_por_regra` no output da tarefa Silver informa a unidade avaliada, o total avaliado, quantas linhas violam cada regra e o tratamento. As checagens são registradas antes do MERGE. Um arquivo ou uma hora pode violar mais de uma regra.

| Regras | Unidade | Tratamento |
| --- | --- | --- |
| Identidade da captura, `coletado_em` válido, SHA-256 da resposta, cardinalidade da precipitação, fuso UTC, unidade em mm e grade horária | Arquivo do recorte | Falhar antes do MERGE |
| Chave horária completa e chave horária única | Hora | Falhar antes do MERGE. A rodada é obrigatória para GFS e pode ser nula para ERA5. Na duplicidade, a contagem inclui todas as linhas da chave repetida |
| Precipitação presente | Hora | Manter a hora como `AUSENTE` com precipitação nula |
| Precipitação não negativa e representável em `DECIMAL(12,3)` | Hora | Manter a hora como `INVALIDA` com precipitação nula |

## 3. Versionamento e reexecução

O MERGE compara `rodada_utc` com igualdade segura para nulos (`<=>`), o que casa a mesma hora ERA5 em reexecuções. Chave inédita é inserida. Chave existente só é atualizada se `nova.coletado_em > atual.coletado_em`. Assim, a captura original e uma captura independente podem coexistir na Silver, com a mesma rodada e hora.

## Critérios de aceite

| ID | Resultado esperado | Verificação |
| --- | --- | --- |
| SIL-01 | Uma rodada ERA5 nula casa dentro da mesma captura. Horas iguais de capturas distintas têm chaves distintas. A expansão respeita o total por fonte. | [Teste da condição do MERGE e output Silver](testes.md#critério-por-tipo-de-verificação) |
| SIL-02 | Para setembro, a carga original insere 2.952 horas. No replay são 32 pedidos válidos, 2.232 horas GFS, 720 ERA5 e zero inserções ou atualizações. | [Output da tarefa Silver](testes.md#execuções-no-databricks) |
| SIL-03 | O placar expõe contagem e tratamento para as 12 regras. Na captura de setembro, 31 das 2.952 horas estão sem precipitação e as outras regras registram zero violações. | [Placar da Silver no replay](../evidencias/setembro-2026/README.md#placar-de-qualidade-da-silver) |
