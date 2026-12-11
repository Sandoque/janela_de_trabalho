# Spec da Etapa 4 — Validação INMET e custo de decisão

## Contexto

O [notebook de validação](../notebooks/05_validar_inmet.py) compara as previsões originais D−1 e D−2 com duas referências. O INMET A701 mede precipitação em um ponto no Mirante de Santana. O ERA5 estima precipitação em uma célula de grade. O recorte desta validação é fixo em setembro de 2026, em São Paulo, das 8h às 12h locais e com limiar de 2 mm.

## 1. Entrada e amostra pareada

- O CSV oficial fica em `/Volumes/<catalogo>/bronze/landing/inmet/A701/2026-ate-2026-11-30.csv`. A leitura usa CP1252, separador `;` e vírgula decimal. O notebook confere o identificador A701 nos metadados, os campos iniciais `Data`, `Hora UTC` e `PRECIPITAÇÃO TOTAL, HORÁRIO (mm)` e calcula o SHA-256 do arquivo.
- Usar as horas 12h, 13h, 14h e 15h UTC para cada dia. Horário duplicado no recorte causa erro. Campo vazio, precipitação negativa, valor não finito ou sentinela `9999` vira nulo. Somar o INMET apenas quando as quatro horas estiverem presentes.
- Usar a Gold principal da captura solicitada, com dois prazos completos por dia, limiar de 2 mm e turno das 11h às 15h UTC. O ERA5 precisa ter o mesmo acumulado para os dois prazos de cada dia. Ambas as referências são avaliadas sobre as mesmas datas com quatro séries completas.

## 2. Contratos de saída

As tabelas Delta são recriadas ao executar a validação. Cada uma inclui `captura_id`.

| Tabela no schema `gold` | Grão e chave lógica | Colunas de negócio |
| --- | --- | --- |
| `validacao_inmet_a701_por_turno` | `captura_id, dia` | `dia DATE`, estação e hash do arquivo, quantidade e lista UTC de horas faltantes, quatro acumulados em mm e `limiar_mm`. `inmet_mm`, `inmet_atingiu_limiar` e `fontes_concordam` ficam nulos quando o INMET está incompleto. |
| `validacao_inmet_a701_metricas` | `captura_id, avaliado, referencia` | Cinco pares. Cada GFS contra cada referência e ERA5 contra INMET. Inclui `turnos`, somas em mm, verdadeiros e falsos positivos e negativos, erro absoluto médio e viés em mm. As quatro contagens devem fechar no total de turnos. |
| `validacao_inmet_a701_cenarios_custo` | `captura_id, referencia, razao_custos, politica` | `turnos`, `falsos_positivos` e `falsos_negativos` são inteiros. `razao_custos` e `perda_relativa` são `DECIMAL(12,3)`. `menor_perda BOOLEAN` marca todas as políticas empatadas no mínimo. |

O [CSV público](../evidencias/setembro-2026/turnos.csv) tem uma linha por dia, com `dia` em ISO, `gfs_d1_mm`, `gfs_d2_mm`, `era5_mm`, `inmet_mm` em milímetros com ponto decimal e `horas_inmet_validas` como inteiro. Célula vazia significa que o acumulado da estação está indisponível.

## 3. Políticas e perda relativa

O [módulo de políticas](../notebooks/politicas.py) compara D−1, D−2, sempre manter e sempre reagendar. Só usa turnos com quatro acumulados presentes e não negativos. Um falso positivo é um reagendamento desnecessário. Um falso negativo é um turno mantido com chuva de pelo menos 2 mm.

Para cada referência, calcular `perda = falsos_positivos + razão × falsos_negativos` com razões 1, 2, 3 e 4. Uma perda unitária equivale a um reagendamento desnecessário. As razões representam cenários simulados. Os erros de D−1 e D−2 devem coincidir com as respectivas matrizes no notebook.

## Critérios de aceite

| ID | Resultado esperado | Verificação |
| --- | --- | --- |
| VAL-01 | Publicar 30 dias e cinco pares nas métricas, com 29 turnos comparáveis em todos os pares. Em 15/09, três horas do INMET estão válidas e o acumulado fica nulo. | [Validação e CSV do estudo](testes.md#execuções-no-databricks) |
| VAL-02 | Em 11/09, INMET 2,8 mm e ERA5 0,0 mm invertem a avaliação. GFS D−1 de 2,3 mm passa de falso alarme para acerto, e GFS D−2 de 0,8 mm passa de acerto para falha ao usar a estação. | [Validação e CSV do estudo](testes.md#execuções-no-databricks) |
| VAL-03 | Publicar 32 cenários. Na razão 2, D−1 e D−2 empatam com perda 14 no INMET. No ERA5, sempre manter tem a menor perda, 12. Valor igual ao limiar conta como chuva e uma amostra sem dias completos causa erro. | [Testes de política e execução do INMET](testes.md#critério-por-tipo-de-verificação) |
