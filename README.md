# Janela de Trabalho — previsão de chuva para planejar serviços externos

[![CI · Testes e Qualidade de Código](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml)

**Para um serviço ao ar livre, vale decidir na véspera ou dois dias antes?** O Janela de Trabalho usa previsões horárias do GFS para simular a decisão de manter ou reagendar um turno. O pipeline roda no **Databricks Free Edition** e mede como a avaliação muda ao trocar a reanálise ERA5 pela chuva observada pelo INMET.

**São Paulo · Setembro de 2026 · 8h às 12h · Reagendamento com previsão de 2 mm ou mais no turno**

[Dashboard no Databricks](https://dbc-4245573d-52c0.cloud.databricks.com/dashboardsv3/01f1f266df3710bbb6a6b58ba6f7f099/published?o=7474655193055102) · [Replay com as cinco tarefas verdes](https://dbc-4245573d-52c0.cloud.databricks.com/jobs/321445589413505/runs/162185557578736?o=7474655193055102) · [Reproduzir localmente](#reproduza-a-análise-sem-databricks) · [Especificações e critérios de aceite](specs/README.md)

![Dashboard do Databricks com 29 turnos comparáveis, quatro mudanças de classe e os resultados de D−1 e D−2 por referência](evidencias/setembro-2026/imagens/dashboard-visao-geral.png)

*Visão geral do painel. A estação A701 atingiu o limiar de 2 mm em 8 dos 29 turnos comparáveis. Os gráficos mostram, por prazo e referência, quantos reagendamentos teriam sido corretos, quantos seriam desnecessários e quantos turnos seriam mantidos com chuva.*

## Em 11/09, o mesmo reagendamento foi falso alarme e acerto

O ERA5 estimou **0,0 mm** no turno e a estação INMET A701 mediu **2,8 mm**. As duas referências avaliam as mesmas previsões e decisões simuladas.

| Prazo | Previsão GFS | Decisão simulada | Avaliação pelo ERA5 | Avaliação pelo INMET |
| --- | ---: | --- | --- | --- |
| D−1 | 2,3 mm | Reagendar | Falso alarme | **Acerto** |
| D−2 | 0,8 mm | Manter | Acerto | **Turno mantido com chuva** |

![Gráficos de concordância e chuva acumulada, com a tabela dos quatro dias em que a avaliação mudou, incluindo 11/09](evidencias/setembro-2026/imagens/dashboard-divergencias.png)

As referências ficaram em lados opostos do limiar em **4 dos 29 turnos comparáveis**, listados na parte inferior do painel. Nos mesmos 29 turnos, a estação mediu **60,0 mm** e o ERA5 estimou **24,9 mm**. O dia 15/09 ficou fora da comparação porque faltou uma medição do INMET. [Dados por turno](evidencias/setembro-2026/turnos.csv)

<details>
<summary>Ver o placar completo de D−1 e D−2</summary>

| Referência | Prazo | Reagendamentos corretos | Reagendamentos desnecessários | Turnos mantidos com chuva ≥ 2 mm |
|---|---|---:|---:|---:|
| ERA5 | D−1 | 0 | 4 | 6 |
| ERA5 | D−2 | 0 | 1 | 6 |
| INMET A701 | D−1 | 2 | 2 | 6 |
| INMET A701 | D−2 | 1 | 0 | 7 |

Pelo INMET, D−2 teria evitado dois reagendamentos desnecessários em relação a D−1 e deixado um turno chuvoso a mais na agenda.

</details>

## Qual decisão custa menos?

Quando perder um turno custa o dobro de um reagendamento desnecessário, **D−1 e D−2 empatam pelo INMET**. Pelo ERA5, **sempre manter** tem a menor perda simulada.

O painel compara quatro políticas, em quatro razões de custo e com duas referências, totalizando **32 cenários**. A perda simulada é `reagendamentos desnecessários + r × turnos mantidos com chuva ≥ 2 mm`. A razão `r` expressa quanto custa perder um turno em relação a um reagendamento desnecessário.

| Custo relativo `r` | Menor perda pelo INMET A701 | Menor perda pelo ERA5 |
|---:|---|---|
| 1 | D−2 (7) | Sempre manter (6) |
| 2 | D−1 e D−2 (14) | Sempre manter (12) |
| 3 | D−1 (20) | Sempre manter (18) |
| 4 | Sempre reagendar (21) | Sempre reagendar (23) |

O estudo usa custos hipotéticos e um mês de dados. O ERA5 descreve uma célula de grade e a estação mede chuva em um ponto. Uma regra operacional exigiria custos reais e validação em outros períodos, locais e condições de chuva.

## Reproduza a análise sem Databricks

Na raiz do repositório, com Python 3.10 ou superior, rode a comparação sobre o CSV versionado. Use `--razao 2` para isolar o cenário do empate. [Dados e instruções de reprodução](evidencias/setembro-2026/README.md)

```powershell
python notebooks/politicas.py evidencias/setembro-2026/turnos.csv
```

## Do dado bruto ao dashboard

```mermaid
flowchart TB
    subgraph pipeline["Pipeline de previsão e reanálise"]
        direction LR
        api["Open-Meteo"] --> landing["Landing"]
        landing --> bronze["Bronze"]
        bronze --> silver["Silver"]
        silver --> gold["Gold"]
    end

    subgraph estudo["Validação e apresentação"]
        direction LR
        inmet["INMET A701"] --> comparacao["Gold de validação"]
        comparacao --> painel["Dashboard AI/BI"]
    end

    pipeline --> estudo
```

| Etapa | O que entrega |
| --- | --- |
| [Landing e Bronze](specs/ingestao.md) | A Landing guarda a resposta original, parâmetros, hora da coleta e SHA-256. A Bronze lê um arquivo por linha com Auto Loader e checkpoints por fonte. |
| [Silver](specs/transformacao.md) | Uma linha por captura, fonte, local, modelo, rodada e hora válida. As regras conferem integridade, cobertura e unicidade e classificam a precipitação. |
| [Gold](specs/gold.md) | Avaliação por turno e prazo, com somas reconciliadas com a Silver. Uma [validação separada](specs/validacao-inmet.md) acrescenta o INMET e os cenários de custo que alimentam o painel. |

**Chave e versão.** Como o Open-Meteo não informa a revisão por linha, a Silver usa `coletado_em`, o horário UTC gravado na Landing. Dentro da mesma captura, o `MERGE` só atualiza uma chave se `nova.coletado_em > atual.coletado_em`. O modo `snapshot` preserva o horário original dos arquivos. A Gold lê GFS e ERA5 da captura solicitada e publica o último recorte executado com o respectivo `captura_id`.

## Evidências da reexecução

![Aba Graph do replay 162185557578736 no Databricks com as cinco tarefas concluídas e status geral Succeeded](evidencias/setembro-2026/imagens/databricks-replay.png)

*Grafo do replay. A extração alimenta as duas tarefas Bronze em paralelo. A Silver reúne as duas saídas antes da publicação da Gold.*

| O que foi conferido | Resultado na captura `setembro_2026_v1` |
| --- | --- |
| Execução do bundle | **5 de 5 tarefas verdes**, 32 arquivos reutilizados e zero arquivos novos na Bronze. [Replay no Databricks](https://dbc-4245573d-52c0.cloud.databricks.com/jobs/321445589413505/runs/162185557578736?o=7474655193055102) |
| Idempotência da Silver | **2.952 linhas inseridas na carga original** e **zero linhas afetadas no replay**. [Histórico e métricas por tarefa](evidencias/setembro-2026/README.md#execuções-no-databricks) |
| Qualidade da Silver | **12 regras** com contagem e tratamento. As 31 horas GFS sem valor foram marcadas como `AUSENTE`. As outras 11 regras registraram zero violações. [Placar por regra](evidencias/setembro-2026/README.md#placar-de-qualidade-da-silver) |
| Reprodução da Gold | **60 avaliações**, duas por dia, com 240 horários conferidos e os mesmos indicadores do replay anterior. [Critérios de aceite](specs/testes.md#execuções-no-databricks) |

<details>
<summary>Ver os resumos da Silver gerados pelo Genie</summary>

O Genie resumiu a saída da tarefa `silver` (`795368850848055`). Os valores abaixo foram conferidos no output original. [Abrir o replay no Databricks](https://dbc-4245573d-52c0.cloud.databricks.com/jobs/321445589413505/runs/162185557578736?o=7474655193055102)

![Resumo do Genie para a regra de precipitação presente, com 2.952 horas avaliadas e 31 violações](evidencias/setembro-2026/imagens/genie-silver-qualidade.png)

*Precipitação presente. As 31 horas sem valor permanecem na Silver com qualidade `AUSENTE` e `precipitacao_mm` nula.*

![Resumo do Genie com as métricas zeradas do MERGE na Silver](evidencias/setembro-2026/imagens/genie-silver-merge.png)

*Idempotência. O MERGE da reexecução teve zero linhas afetadas, inseridas, atualizadas ou excluídas.*

</details>

## Fontes e regra da simulação

- **GFS via Open-Meteo Single Runs.** A previsão de cada prazo usa uma única rodada, inicializada às 00h UTC no dia escolhido. A decisão simulada é às 8h de Brasília. A disponibilidade da rodada até esse horário é uma premissa baseada no atraso típico de publicação. [Documentação da Single Runs API](https://open-meteo.com/en/docs/single-runs-api)
- **ERA5 via Open-Meteo Historical Weather.** Referência em grade para os mesmos horários. O campo de precipitação é o acumulado da hora anterior. Assim, o turno das 8h às 12h soma as quatro leituras marcadas das 9h às 12h locais. [Documentação da Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- **INMET A701.** A estação automática São Paulo–Mirante de Santana, código WMO 86910, é a referência observada. Foram usadas as medições horárias do arquivo oficial de 2026 com corte em 30/11. [Dados históricos do INMET](https://portal.inmet.gov.br/dadoshistoricos/) · [Identificação da estação](https://portal.inmet.gov.br/uploads/notastecnicas/Nota_frio_SP20230110_VM_2.pdf#page=2)

## Como executar no Databricks Free Edition

Use o Databricks CLI com um perfil OAuth para o workspace. O catálogo padrão é `janela_de_trabalho`. A identidade precisa de acesso para criar os schemas e volumes do projeto e usar o SQL Warehouse `Serverless Starter Warehouse`. Para usar outro warehouse, passe `--var "warehouse_dashboard=<id-do-warehouse>"` nos comandos do bundle.

```powershell
git clone https://github.com/Sandoque/janela_de_trabalho.git
cd janela_de_trabalho
databricks auth login --profile lab
databricks bundle validate --profile lab --target dev --strict
databricks bundle deploy --profile lab --target dev
databricks bundle run janela_de_trabalho --profile lab --target dev
```

O [notebook de conectividade](notebooks/00_validar_endpoints.py) testa os dois endpoints do Open-Meteo. Para reexecutar a captura gravada, mantenha o mesmo `captura_id` e use o modo `snapshot`.

```powershell
databricks bundle run janela_de_trabalho --profile lab --target dev --params 'modo=snapshot,captura_id=setembro_2026_v1'
```

O Job também aceita `catalogo`, `local_id`, `data_inicio`, `data_fim` e `limiar_mm`. O ponto disponível é `sp`, com recortes de 1 a 31 dias. Use um novo `captura_id` para uma coleta independente.

### Captura local se o workspace estiver sem acesso à API

Com Python 3.10 ou superior, gere a landing localmente e copie os JSONs para o volume do projeto, preservando a estrutura de pastas. O catálogo, o schema `bronze` e o volume `landing` precisam existir antes da cópia.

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
databricks bundle run janela_de_trabalho --profile lab --target dev --params modo=snapshot
```

### Validação com INMET e dashboard

1. Extraia o CSV da estação A701 do [ZIP oficial de 2026](https://portal.inmet.gov.br/dadoshistoricos/).
2. Grave o CSV como `/Volumes/janela_de_trabalho/bronze/landing/inmet/A701/2026-ate-2026-11-30.csv`.
3. Execute o [notebook de validação](notebooks/05_validar_inmet.py) depois do Job principal no recorte padrão de setembro. Use o mesmo `captura_id` do Job para conferir a procedência das previsões e do ERA5.
4. Abra o dashboard **Janela de Trabalho - INMET e ERA5** no workspace. O bundle instala a [definição do painel](dashboards/janela_de_trabalho.lvdash.json), que consulta as tabelas Gold de validação. A seção de custos usa `validacao_inmet_a701_cenarios_custo`, publicada pelo notebook de validação.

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

## Testes e qualidade de código

O GitHub Actions roda Ruff e pytest em Python 3.10 e 3.12. Na execução da `main` que acompanha o replay documentado, passaram **20 testes**, com **84,38% de cobertura**. O mínimo de cobertura dos módulos Python de extração e análise é 60%. [CI da main](https://github.com/Sandoque/janela_de_trabalho/actions/runs/48782770446) · [Matriz de aceite](specs/testes.md#critério-por-tipo-de-verificação)

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check .
uv run --locked pytest --cov
```
