# Reprodução do estudo de setembro de 2026

O [CSV de turnos](turnos.csv) contém os acumulados de 30 turnos em São Paulo, das 8h às 12h no fuso `America/Sao_Paulo`. Cada linha identifica um dia. As colunas de precipitação estão em milímetros. Em 15/09, a A701 tem três das quatro horas esperadas e a célula `inmet_mm` fica vazia. A comparação usa apenas os **29 turnos completos nas quatro séries**, inclusive quando o ERA5 é a referência.

Os valores vêm da saída do [notebook de validação](../../notebooks/05_validar_inmet.py) para a captura `setembro_2026_v1`. O CSV guarda somente acumulados diários usados no estudo. A estação é a A701, São Paulo–Mirante de Santana. O arquivo original do INMET com corte em 30/11 apresentou SHA-256 `b2c00b264357eee4c4df98aec44388db128ac86c53cd66b8255ff7c26b368e49`. As previsões são GFS via Single Runs, e a referência de grade é ERA5 via Historical Weather API. [Dados históricos do INMET](https://portal.inmet.gov.br/dadoshistoricos/) · [Single Runs](https://open-meteo.com/en/docs/single-runs-api) · [Historical Weather](https://open-meteo.com/en/docs/historical-weather-api)

## Executar a comparação localmente

```powershell
python notebooks/politicas.py evidencias/setembro-2026/turnos.csv
```

O programa compara quatro políticas em cada referência e mantém os empates. O limiar padrão é 2 mm, inclusivo, e a razão de custos assume valores 1, 2, 3 e 4. Uma unidade representa um reagendamento desnecessário. Um turno mantido que chega a 2 mm ou mais custa `r` unidades. Para comparar só uma razão, use `--razao 2.5`. Esse parâmetro representa um cenário de custo e a CLI também aceita `--limiar-mm` para explorar outro limiar sobre os mesmos turnos exportados. Os valores de custo são hipóteses de simulação.

## Execuções no Databricks

Os valores abaixo foram conferidos nos resultados das tarefas das execuções de 7 e 11 de dezembro de 2026. Os IDs permitem localizar as execuções no workspace do curso.

| Evidência | Carga original `843602917634608` | Replay original `563326344786063` | Replay após isolamento `384975076523518` | Replay com placar por regra `162185557578736` |
| --- | ---: | ---: | ---: | ---: |
| Tarefas concluídas com sucesso | 5/5 | 5/5 | 5/5 | 5/5 |
| Arquivos novos na Landing | 32 | 0 | 0 | 0 |
| Arquivos reutilizados na Landing | 0 | 32 | 32 | 32 |
| Arquivos novos na Bronze, GFS + ERA5 | 31 + 1 | 0 + 0 | 0 + 0 | 0 + 0 |
| Silver, linhas inseridas | 2.952 | 0 | 0 | 0 |
| Silver, linhas atualizadas | 0 | 0 | 0 | 0 |
| Gold, avaliações por turno e prazo | 60 | 60 | 60 | 60 |
| Gold, horários conferidos na grade | 240 | 240 | 240 | 240 |

Para consultar as métricas sem acesso ao histórico do Delta, abra o output da tarefa `silver` no run de replay. No workspace, a mesma prova também pode ser obtida pela consulta `DESCRIBE HISTORY janela_de_trabalho.silver.precipitacao_horaria` e pelas propriedades `numTargetRowsInserted` e `numTargetRowsUpdated` da operação `MERGE`.

A execução de validação `288528864367186` publicou 32 linhas na Gold com quatro políticas, quatro razões de custo e duas referências. A consulta do dashboard foi conferida no SQL Warehouse e retornou oito combinações de referência e razão de custo, cada uma com 29 turnos comparáveis. No cenário de razão 2, D−1 e D−2 empataram com o INMET A701, enquanto sempre manter teve a menor perda simulada com o ERA5.

## Placar de qualidade da Silver

O replay de 11 de dezembro de 2026 reutilizou a captura `setembro_2026_v1`. As 31 horas sem valor são do GFS e correspondem ao instante de inicialização das rodadas. A Gold reproduziu os indicadores do replay anterior. Abra o output da tarefa `silver` e procure `qualidade_por_regra` e `merge`. [Replay com o placar](https://dbc-4245573d-52c0.cloud.databricks.com/jobs/321445589413505/runs/162185557578736?o=7474655193055102)

| Regra | Avaliadas | Violações | Tratamento |
| --- | ---: | ---: | --- |
| Identidade da captura | 32 arquivos | 0 | Falhar antes do MERGE |
| `coletado_em` válido | 32 arquivos | 0 | Falhar antes do MERGE |
| SHA-256 da resposta | 32 arquivos | 0 | Falhar antes do MERGE |
| Cardinalidade da precipitação | 32 arquivos | 0 | Falhar antes do MERGE |
| Fuso UTC | 32 arquivos | 0 | Falhar antes do MERGE |
| Unidade em milímetros | 32 arquivos | 0 | Falhar antes do MERGE |
| Grade horária | 32 arquivos | 0 | Falhar antes do MERGE |
| Chave horária completa | 2.952 horas | 0 | Falhar antes do MERGE |
| Chave horária única | 2.952 horas | 0 | Falhar antes do MERGE |
| Precipitação presente | 2.952 horas | **31** | Manter como `AUSENTE` com precipitação nula |
| Precipitação não negativa | 2.952 horas | 0 | Manter como `INVALIDA` com precipitação nula |
| Precipitação representável em `DECIMAL(12,3)` | 2.952 horas | 0 | Manter como `INVALIDA` com precipitação nula |
