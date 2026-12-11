# Spec da Etapa 3 — Indicadores Gold

## Contexto

O [notebook Gold](../notebooks/04_gold.py) simula uma decisão por dia e prazo e compara as decisões com a reanálise ERA5. A [validação INMET](validacao-inmet.md) usa essa saída para avaliar as mesmas previsões com a estação.

## 1. Grade e regras de decisão

Para cada dia do intervalo inclusivo, gerar dois prazos, D−1 e D−2. O turno cobre 8h a 12h no fuso `America/Sao_Paulo`. Somar os quatro valores com hora válida às 9h, 10h, 11h e 12h locais, pois cada leitura representa a precipitação da hora anterior.

A decisão simulada é às 8h locais do dia D−1 ou D−2. Usar a rodada GFS iniciada às 00h UTC desse mesmo dia. O Job verifica que a inicialização precede a decisão. A publicação da rodada até o horário da decisão é uma premissa do estudo. As duas junções leem horas `OK` da mesma captura e do mesmo local. O GFS casa pela rodada e pela hora válida, e o ERA5 casa pela hora válida com rodada nula.

O limiar padrão é 2 mm, inclusivo. O Job aceita valores de 0,001 a 1.000 mm, com resolução de 0,001 mm. A previsão decide manter ou reagendar. A referência determina como a decisão é avaliada.

| Previsão do turno | Referência do turno | Resultado |
| --- | --- | --- |
| ≥ limiar | ≥ limiar | `ACERTO_REAGENDAR` |
| ≥ limiar | < limiar | `REAGENDAMENTO_DESNECESSARIO` |
| < limiar | ≥ limiar | `JANELA_MANTIDA_ACIMA_LIMIAR` |
| < limiar | < limiar | `ACERTO_MANTER` |
| Qualquer acumulado nulo | | `SEM_COBERTURA` |

## 2. Contratos de saída

| Tabela Delta | Grão e chave lógica | Campos e invariantes |
| --- | --- | --- |
| `gold.simulacao_por_janela` | `captura_id, local_id, dia, dias_antecedencia` | `dia` é `DATE`. `inicio_utc`, `fim_utc`, `decisao_utc` e `rodada_utc` são timestamps em UTC. `horas_previsao` e `horas_referencia` variam de 0 a 4. `prevista_mm` e `referencia_mm` são acumulados com três casas, nulos se faltarem horas na série. O limiar é `DECIMAL(12,3)`. Inclui `resultado` e `comparavel`. |
| `gold.desempenho_por_prazo` | `captura_id, local_id, dias_antecedencia, limiar_mm` no recorte publicado | Inclui datas inicial e final, contagens de cobertura e classes, soma dos acumulados em mm, erro absoluto médio e viés previsão menos referência em mm. As quatro classes e as métricas de erro usam somente dias completos nos dois prazos. |

As duas tabelas são recriadas a cada execução e expõem o último recorte publicado. A Silver guarda a série por captura. A Gold exige a mesma amostra comparável nos dois prazos e pelo menos um dia completo em comum. Também reconcilia a soma das classes com o número de dias comparáveis e os totais em mm com as horas consumidas da Silver.

## Critérios de aceite

| ID | Resultado esperado | Verificação |
| --- | --- | --- |
| GLD-01 | Previsão e referência do mesmo turno vêm da captura solicitada, mesmo que a Silver tenha outras versões das mesmas horas. | [Teste de isolamento da junção](testes.md#testes-locais) |
| GLD-02 | O Job gera duas avaliações e oito combinações hora/prazo por dia, sem chave duplicada ou rodada iniciada após ou no horário da decisão. Para setembro, são 60 avaliações, 240 combinações e 30 dias comparáveis por prazo frente ao ERA5. | [Output da tarefa Gold](testes.md#execuções-no-databricks) |
