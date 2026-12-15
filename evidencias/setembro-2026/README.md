# Reprodução do estudo de setembro de 2026

O [CSV de turnos](turnos.csv) contém os acumulados de 30 turnos em São Paulo, das 8h às 12h no fuso `America/Sao_Paulo`. Cada linha identifica um dia. As colunas de precipitação estão em milímetros. Em 15/09, a A701 tem três das quatro horas esperadas e a célula `inmet_mm` fica vazia. A comparação usa apenas os **29 turnos completos nas quatro séries**, inclusive quando o ERA5 é a referência.

Os valores vêm da saída do [notebook de validação](../../notebooks/05_validar_inmet.py) para a captura `setembro_2026_v1`. O CSV guarda somente acumulados diários usados no estudo. A estação é a A701, São Paulo–Mirante de Santana. O arquivo original do INMET com corte em 30/11 apresentou SHA-256 `b2c00b264357eee4c4df98aec44388db128ac86c53cd66b8255ff7c26b368e49`. As previsões são GFS via Single Runs, e a referência de grade é ERA5 via Historical Weather API. [Dados históricos do INMET](https://portal.inmet.gov.br/dadoshistoricos/) · [Single Runs](https://open-meteo.com/en/docs/single-runs-api) · [Historical Weather](https://open-meteo.com/en/docs/historical-weather-api)

## Executar a comparação localmente

```powershell
python notebooks/politicas.py evidencias/setembro-2026/turnos.csv
```

O programa compara quatro políticas em cada referência e mantém os empates. O limiar padrão é 2 mm, inclusivo, e a razão de custos assume valores 1, 2, 3 e 4. Uma unidade representa um reagendamento desnecessário. Um turno mantido que chega a 2 mm ou mais custa `r` unidades. Para comparar só uma razão, use `--razao 2.5`. Esse parâmetro representa um cenário de custo e a CLI também aceita `--limiar-mm` para explorar outro limiar sobre os mesmos turnos exportados. Os valores de custo são hipóteses de simulação.

## Execuções no Databricks

Os valores da tabela e o print registram as execuções de 7 e 11 de dezembro de 2026, anteriores à alteração do bundle para `STANDARD`. Os IDs permitem localizar as execuções no workspace do curso.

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

![Grafo do replay anterior 162185557578736 com as cinco tarefas bem-sucedidas](imagens/databricks-replay.png)

### Replay em STANDARD

Em 15 de dezembro de 2026, o Job `321445589413505` reexecutou `setembro_2026_v1` em modo `snapshot`. A API de execuções registrou `effective_performance_target = STANDARD` para o run `256938091558047`.

| Verificação | Resultado |
| --- | --- |
| Tarefas | `extrair`, `bronze_previsao`, `bronze_referencia`, `silver` e `gold` com status `SUCCESS` |
| Landing e Bronze | 32 arquivos reutilizados e zero arquivos novos nas duas Bronze |
| MERGE da Silver | Tarefa `752203462209572` com zero linhas afetadas, inseridas, atualizadas ou excluídas |
| Qualidade da Silver | 31 horas GFS sem valor e zero violações nas outras 11 regras |
| Gold | 60 avaliações e 240 horários conferidos, com os mesmos indicadores do replay anterior |

Para consultar as métricas sem acesso ao histórico do Delta, abra o output da tarefa `silver` no run de replay. No workspace, a mesma prova também pode ser obtida pela consulta `DESCRIBE HISTORY janela_de_trabalho.silver.precipitacao_horaria` e pelas propriedades `numTargetRowsInserted` e `numTargetRowsUpdated` da operação `MERGE`.

A execução de validação `288528864367186` publicou 32 linhas na Gold com quatro políticas, quatro razões de custo e duas referências. A consulta do dashboard foi conferida no SQL Warehouse e retornou oito combinações de referência e razão de custo, cada uma com 29 turnos comparáveis. No cenário de razão 2, D−1 e D−2 empataram com o INMET A701, enquanto sempre manter teve a menor perda simulada com o ERA5.

## Placar de qualidade da Silver

O replay `162185557578736`, de 11 de dezembro de 2026, reutilizou a captura `setembro_2026_v1`. As 31 horas sem valor são do GFS e correspondem ao instante de inicialização das rodadas. A Gold reproduziu os indicadores do replay anterior. No workspace, o output da tarefa `silver` contém os blocos `qualidade_por_regra` e `merge`. [Print público do replay](imagens/databricks-replay.png)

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

<details>
<summary>Resumos da Silver gerados pelo Genie</summary>

O Genie resumiu a saída da tarefa `silver` (`795368850848055`). Os valores foram conferidos no output original.

![Resumo da regra de precipitação presente com 2.952 horas avaliadas e 31 violações](imagens/genie-silver-qualidade.png)

As 31 horas permanecem na Silver como `AUSENTE`, com precipitação nula.

![Resumo do MERGE da Silver com zero linhas afetadas](imagens/genie-silver-merge.png)

Na reexecução, o MERGE afetou zero linhas. Inserções, atualizações e exclusões também ficaram zeradas.

</details>

## Reconciliação da Gold

Para os 30 dias completos frente ao ERA5, a soma dos valores horários da Silver bateu com o acumulado da Gold por prazo. São 120 horas por série em cada prazo, com quatro horas por turno.

| Prazo | GFS na Silver | GFS na Gold | ERA5 na Silver | ERA5 na Gold |
| --- | ---: | ---: | ---: | ---: |
| D−1 | 29,1 mm | 29,1 mm | 24,9 mm | 24,9 mm |
| D−2 | 15,9 mm | 15,9 mm | 24,9 mm | 24,9 mm |

O notebook também reconcilia as contagens das classes com o total de dias comparáveis. A validação conjunta com o INMET, feita em seguida, usa os 29 dias com cobertura nas quatro séries. [Checagens da Gold](../../notebooks/04_gold.py)

## Resultados da comparação

![Concordância no limiar, acumulados e os quatro dias em que a avaliação mudou](imagens/dashboard-divergencias.png)

Nos mesmos 29 turnos, a estação INMET A701 (São Paulo–Mirante de Santana, WMO 86910) mediu **60,0 mm** e o ERA5 estimou **24,9 mm**. Em 11/09, D−1 indicou reagendar com 2,3 mm e passou de falso alarme pelo ERA5 para acerto pelo INMET. D−2 indicou manter com 0,8 mm e passou de acerto pelo ERA5 para turno mantido com chuva pelo INMET. [CSV por turno](turnos.csv) · [Identificação da estação](https://portal.inmet.gov.br/uploads/notastecnicas/Nota_frio_SP20230110_VM_2.pdf#page=2)

| Referência | Prazo | Reagendamentos corretos | Reagendamentos desnecessários | Turnos mantidos com chuva ≥ 2 mm |
| --- | --- | ---: | ---: | ---: |
| ERA5 | D−1 | 0 | 4 | 6 |
| ERA5 | D−2 | 0 | 1 | 6 |
| INMET A701 | D−1 | 2 | 2 | 6 |
| INMET A701 | D−2 | 1 | 0 | 7 |

| Razão de custo (`r`) | Menor perda pelo INMET A701 | Menor perda pelo ERA5 |
| ---: | --- | --- |
| 1 | D−2 (7) | Sempre manter (6) |
| 2 | D−1 e D−2 (14) | Sempre manter (12) |
| 3 | D−1 (20) | Sempre manter (18) |
| 4 | Sempre reagendar (21) | Sempre reagendar (23) |

## Reprodução no Databricks

Siga os [comandos do bundle](../../README.md#como-executar-no-databricks-free-edition) na raiz do repositório. O catálogo padrão é `janela_de_trabalho` e o warehouse esperado é `Serverless Starter Warehouse`. Para apontar para outro warehouse, passe `--var "warehouse_dashboard=<id-do-warehouse>"` nos comandos do bundle. O acesso precisa permitir a criação dos objetos no catálogo e o uso do warehouse.

O Job aceita `catalogo`, `local_id`, `data_inicio`, `data_fim`, `captura_id`, `limiar_mm` e `modo`. O local disponível é `sp` e o intervalo inclusivo aceita de 1 a 31 dias. Use outro `captura_id` para uma coleta independente. [Parâmetros do bundle](../../databricks.yml)

### Captura local e replay

O [notebook de conectividade](../../notebooks/00_validar_endpoints.py) testa os endpoints do Open-Meteo. Caso a coleta precise ser feita localmente, gere os JSONs com Python 3.10 ou superior e copie-os para a Landing preservando a estrutura de pastas. O catálogo, o schema e o volume devem existir antes da cópia.

```powershell
python notebooks/janela.py --saida snapshots
$capturas = (Resolve-Path -LiteralPath snapshots).Path
$volume = 'dbfs:/Volumes/janela_de_trabalho/bronze/landing'
Get-ChildItem -LiteralPath $capturas -Recurse -File -Filter '*.json' | ForEach-Object {
    $relativo = $_.FullName.Substring($capturas.Length + 1).Replace('\', '/')
    $pasta = $relativo.Substring(0, $relativo.LastIndexOf('/'))
    databricks fs mkdir "$volume/$pasta" --profile lab
    if ($LASTEXITCODE) { throw "Falha ao criar $pasta no volume." }
    databricks fs cp $_.FullName "$volume/$relativo" --profile lab
    if ($LASTEXITCODE) { throw "Falha ao copiar $relativo." }
}
databricks bundle run janela_de_trabalho --profile lab --target dev --params 'modo=snapshot,captura_id=setembro_2026_v1'
```

### Validação com INMET

1. Extraia o CSV da A701 do [ZIP oficial de 2026](https://portal.inmet.gov.br/dadoshistoricos/).
2. Grave o CSV em `/Volumes/janela_de_trabalho/bronze/landing/inmet/A701/2026-ate-2026-11-30.csv`.
3. Rode o [notebook de validação](../../notebooks/05_validar_inmet.py) após o Job do recorte de setembro com o mesmo `captura_id`. Ele publica as tabelas Gold que alimentam a [definição do painel](../../dashboards/janela_de_trabalho.lvdash.json).

### Consultas para conferir o resultado

```sql
SELECT dia, inmet_mm, era5_mm, gfs_d1_mm, gfs_d2_mm, fontes_concordam
FROM janela_de_trabalho.gold.validacao_inmet_a701_por_turno
WHERE dia = DATE '2026-09-11';

SELECT avaliado, referencia, turnos, verdadeiros_positivos,
       falsos_positivos, falsos_negativos, erro_absoluto_medio_mm
FROM janela_de_trabalho.gold.validacao_inmet_a701_metricas
ORDER BY referencia, avaliado;

SELECT referencia, razao_custos, politica, perda_relativa
FROM janela_de_trabalho.gold.validacao_inmet_a701_cenarios_custo
WHERE menor_perda
ORDER BY referencia, razao_custos, politica;

DESCRIBE HISTORY janela_de_trabalho.silver.precipitacao_horaria;
```
