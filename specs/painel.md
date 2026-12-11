# Spec da Etapa 5 — Painel no Databricks

## Contexto

O painel **Janela de Trabalho - INMET e ERA5** mostra como a referência altera a avaliação de D−1 e D−2 e a política de menor perda. O [bundle](../databricks.yml) publica a [definição Lakeview](../dashboards/janela_de_trabalho.lvdash.json) no SQL Warehouse com `embed_credentials: false`. O leitor usa as próprias permissões. A [Gold de validação](validacao-inmet.md) fornece todos os dados do painel.

## 1. Contrato entre datasets e Gold

| Dataset | Tabela Gold | Apresentação |
| --- | --- | --- |
| `cobertura` | `validacao_inmet_a701_por_turno` | Total comparável, dias com mudança de classe e dias em que o INMET atingiu o limiar |
| `placar` | `validacao_inmet_a701_metricas` | Acertos de reagendar, falsos alarmes e turnos chuvosos mantidos, por prazo e referência |
| `classes` | `validacao_inmet_a701_por_turno` | Quatro categorias de concordância sobre o limiar, considerando os dias com INMET |
| `acumulado` | `validacao_inmet_a701_metricas` | Acumulados em mm do INMET e do ERA5 sobre a mesma amostra |
| `divergencias` | `validacao_inmet_a701_por_turno` | Datas em que as referências discordam, acumulados das quatro séries e mudança de avaliação do ERA5 para o INMET |
| `menor_perda_por_cenario` | `validacao_inmet_a701_cenarios_custo` | Uma linha por referência e razão de custo, com todos os nomes empatados, menor perda e número de turnos |

## Critérios de aceite

| ID | Resultado esperado | Verificação |
| --- | --- | --- |
| PNL-01 | Mostrar 29 turnos comparáveis e quatro mudanças de classe. O detalhe de 11/09 permite explicar a mudança para os dois prazos. | [Resultados da validação e SQL de conferência](testes.md#execuções-no-databricks) |
| PNL-02 | A consulta de custo retorna oito combinações, cada uma com 29 turnos. Na linha do INMET de razão 2, os dois prazos aparecem juntos. | [Conferência no SQL Warehouse](testes.md#execuções-no-databricks) |
