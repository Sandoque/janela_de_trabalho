# Spec da Etapa 6 — Testes e critérios de aceite

## Contexto

O [CI](../.github/workflows/ci.yml) roda Ruff e pytest em Python 3.10 e 3.12 nos pushes e pull requests de `dev` e `main`. O mínimo de cobertura de linhas é 60% para `janela`, `consultas` e `politicas`, conforme o [pyproject.toml](../pyproject.toml). Os testes locais usam respostas simuladas, arquivos temporários, SQLite em memória e o CSV versionado. As checagens de Spark, Auto Loader, Delta e Lakeview têm evidência própria no Databricks.

## Testes locais

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check .
uv run --locked pytest --cov
```

| Critério | Testes existentes |
| --- | --- |
| ING-01 | [test_janela.py](../tests/test_janela.py) · `test_planeja_rodadas_d1_e_d2_na_virada_do_mes`, `test_planejamento_rejeita_local_ou_intervalo_invalidos`, `test_resposta_rejeita_unidade_fuso_ou_grade_invalidos` e `test_resposta_rejeita_horarios_duplicados_mesmo_com_contagem_correta` |
| ING-02 | [test_janela.py](../tests/test_janela.py) · `test_snapshot_reutiliza_arquivos_e_preserva_a_versao`, `test_snapshot_rejeita_arquivo_com_checksum_incorreto`, `test_snapshot_ausente_falha_sem_consultar_a_api` e `test_captura_incompleta_nao_grava_arquivo` |
| SIL-01 | [test_capturas.py](../tests/test_capturas.py) · `test_chave_do_merge_respeita_a_captura_e_casa_rodadas_nulas` |
| GLD-01 | [test_capturas.py](../tests/test_capturas.py) · `test_gold_reproduz_captura_original_sem_misturar_as_duas_fontes` |
| VAL-03 | [test_politicas.py](../tests/test_politicas.py) · `test_estudo_reproduz_o_ponto_de_empate_e_inclui_as_politicas_sem_previsao`, `test_o_limiar_inclui_o_valor_exato_e_a_razao_aceita_fracoes` e `test_sem_cobertura_em_comum_nao_vira_perda_zero` |

Os testes de requisição em [test_janela.py](../tests/test_janela.py) também exercitam a espera crescente em falhas transitórias e a resposta imediata aos demais erros HTTP simulados. O teste da Silver verifica a condição de junção em SQLite. O comportamento do MERGE Delta é conferido no replay.

## Execuções no Databricks

O [registro de setembro](../evidencias/setembro-2026/README.md#execuções-no-databricks) guarda os IDs e as contagens. Os links das execuções exigem acesso ao workspace.

| Evidência | Onde conferir |
| --- | --- |
| Carga `843602917634608` e replay original `563326344786063` | [Histórico de cargas e replays](../evidencias/setembro-2026/README.md#execuções-no-databricks) |
| Replay após isolar as capturas `384975076523518` | Outputs das cinco tarefas. Em `silver`, ver o bloco `merge` com inserções, atualizações e linhas afetadas iguais a zero. Em `gold`, ver 60 avaliações e 240 horários conferidos. [Abrir o replay](https://dbc-4245573d-52c0.cloud.databricks.com/jobs/321445589413505/runs/384975076523518?o=7474655193055102) |
| Replay com placar por regra `162185557578736` | O output de `silver` registra as 12 regras e o MERGE com zero linhas afetadas. As cinco tarefas ficaram verdes e o resultado da Gold foi igual ao do replay anterior. [Contagens e tratamentos](../evidencias/setembro-2026/README.md#placar-de-qualidade-da-silver) |
| Validação INMET `288528864367186` | Output de `validar_inmet` com `captura_id`, hash da estação, 30 turnos, cinco pares de métricas e 32 cenários de custo. Os acumulados de 11/09 e a lacuna de 15/09 também estão no [CSV de turnos](../evidencias/setembro-2026/turnos.csv). [Abrir a validação](https://dbc-4245573d-52c0.cloud.databricks.com/?o=7474655193055102#job/508845531575076/run/288528864367186) |
| Painel publicado | As seis consultas da [definição do painel](../dashboards/janela_de_trabalho.lvdash.json) foram conferidas no SQL Warehouse. A cobertura retornou 29 turnos e quatro mudanças de classe. A tabela de divergências incluiu 11/09 com a inversão esperada e a consulta de custos retornou oito combinações. As [consultas do README](../README.md#consultas-para-conferir-o-resultado) reproduzem o caso de 11/09, as métricas e os mínimos de custo. [Abrir o painel](https://dbc-4245573d-52c0.cloud.databricks.com/dashboardsv3/01f1f266df3710bbb6a6b58ba6f7f099/published?o=7474655193055102) |

Para repetir a prova integrada, executar o [Job no modo snapshot](../README.md#como-executar-no-databricks-free-edition) com `captura_id=setembro_2026_v1`. Conferir os resultados no output de cada tarefa. Em seguida, executar o [notebook de validação](../notebooks/05_validar_inmet.py) com a mesma captura. Para consultar métricas do Delta, usar `DESCRIBE HISTORY janela_de_trabalho.silver.precipitacao_horaria` e as propriedades `numTargetRowsInserted` e `numTargetRowsUpdated` do MERGE correspondente.

## Critério por tipo de verificação

| Critérios | Testes locais | Evidência integrada |
| --- | --- | --- |
| [ING-01, ING-02 e ING-03](ingestao.md#critérios-de-aceite) | Grade, resposta e replay da Landing | `extrair`, `bronze_previsao` e `bronze_referencia` comprovam a carga e o replay por fonte |
| [SIL-01, SIL-02 e SIL-03](transformacao.md#critérios-de-aceite) | Igualdade de rodada nula e isolamento da chave | `silver` confere a expansão, registra zero alterações no replay e informa violações e tratamento por regra |
| [GLD-01 e GLD-02](gold.md#critérios-de-aceite) | Junção com duas capturas coexistentes | `gold` confere unicidade, cobertura e reconciliação dos indicadores |
| [VAL-01, VAL-02 e VAL-03](validacao-inmet.md#critérios-de-aceite) | CSV e regras de custo, empate, limiar e amostra vazia | `validar_inmet` confirma amostra, métricas, proveniência e cenários |
| [PNL-01 e PNL-02](painel.md#critérios-de-aceite) | CSV disponível para conferência manual da amostra | Consultas do painel conferidas no SQL Warehouse |
