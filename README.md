# Janela de Trabalho — previsão de chuva para planejar serviços externos

[![CI · Testes e Qualidade de Código](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml)

Um projeto de engenharia de dados no **Databricks Free Edition** que simula quando manter ou reagendar um turno de trabalho ao ar livre. O lakehouse compara duas decisões, **na véspera (D−1)** ou **dois dias antes (D−2)**, usando previsões horárias do GFS. A avaliação usa tanto a reanálise ERA5 quanto a chuva medida pelo INMET.

O estudo de caso cobre **São Paulo em setembro de 2026**, no turno **das 8h às 12h**, com reagendamento simulado quando a previsão atinge **2 mm no turno**.

[Especificações e critérios de aceite](specs/README.md) · [Reproduzir o estudo sem Databricks](evidencias/setembro-2026/README.md) · [Abrir a definição do dashboard](dashboards/janela_de_trabalho.lvdash.json)

## O que acontece quando a referência muda?

A estação automática **A701, Mirante de Santana**, e o ERA5 classificaram o turno de maneira diferente em **4 dos 29 dias comparáveis**. A estação mediu **60,0 mm** nesses turnos, enquanto o ERA5 estimou **24,9 mm**. A avaliação usa as mesmas datas para as duas referências. Em 15/09, faltou uma medição da estação no turno.

| Referência | Prazo | Reagendamentos corretos | Reagendamentos desnecessários | Turnos mantidos com chuva ≥ 2 mm |
|---|---|---:|---:|---:|
| ERA5 | D−1 | 0 | 4 | 6 |
| ERA5 | D−2 | 0 | 1 | 6 |
| INMET A701 | D−1 | 2 | 2 | 6 |
| INMET A701 | D−2 | 1 | 0 | 7 |

**Em 11/09**, D−1 previa **2,3 mm** e levaria ao reagendamento. O ERA5 estimou **0,0 mm**, classificando a decisão como falso alarme. O INMET mediu **2,8 mm**, classificando a mesma decisão como acerto. D−2 previa **0,8 mm** e manteria o turno, o que é acerto pelo ERA5 e falha pelo INMET.

Com a estação como referência, decidir em D−2 teria evitado **dois reagendamentos desnecessários** em relação a D−1, ao custo de manter **um turno chuvoso a mais**. O resultado é do recorte estudado. O ERA5 descreve uma célula de grade e a estação mede a chuva em um ponto.

## Quando vale decidir na véspera?

O painel compara D−1 e D−2 também com duas políticas simples, **sempre manter** e **sempre reagendar**. A perda simulada soma `reagendamentos desnecessários + r × turnos mantidos com chuva ≥ 2 mm`. O fator `r` é quanto custa perder um turno em relação a um reagendamento desnecessário. As duas referências usam os mesmos 29 turnos.

| Custo relativo `r` | Menor perda usando INMET A701 | Menor perda usando ERA5 |
|---:|---|---|
| 1 | D−2 (7) | Sempre manter (6) |
| 2 | D−1 e D−2 (14) | Sempre manter (12) |
| 3 | D−1 (20) | Sempre manter (18) |
| 4 | Sempre reagendar (21) | Sempre reagendar (23) |

Com o INMET, o empate entre os dois prazos acontece em `r = 2`. Com o ERA5, **sempre manter** tem menos perdas que ambos os prazos em cada razão testada. A razão é hipotética e as políticas vencedoras são descritivas deste mês. Para calibrar uma regra operacional, seria preciso medir custos reais e testar em outros meses, locais e condições de chuva.

```powershell
python notebooks/politicas.py evidencias/setembro-2026/turnos.csv
```

## Pipeline e reexecução

```text
Open-Meteo → Landing → Auto Loader (Bronze) → MERGE + qualidade (Silver) → Gold
INMET A701 + Gold do pipeline → Gold da validação → Dashboard Databricks AI/BI
```

| Etapa | O que entrega |
|---|---|
| **Landing** | Uma captura por pedido, com a resposta original, parâmetros, horário da coleta e checksum SHA-256. |
| **Bronze** | Um arquivo por linha. O mesmo notebook é parametrizado por fonte, com checkpoints separados para GFS e ERA5. |
| **Silver** | Uma linha por captura, fonte, local, modelo, rodada e hora válida. As regras conferem identidade, integridade, cobertura e unicidade. Precipitação ausente fica nula. |
| **Gold** | Simulação por turno e prazo para a captura escolhida. A validação separada publica o desempenho frente ao INMET e a sensibilidade às razões de custos. |

**Versão da Silver.** Como as respostas do Open-Meteo não trazem um timestamp de revisão por linha, o pipeline usa `coletado_em`, a data e hora UTC da coleta gravada no JSON da landing. Para uma chave existente dentro da mesma captura, o `MERGE` só atualiza a linha se `nova.coletado_em > atual.coletado_em`. A Gold filtra previsões e ERA5 pelo `captura_id` pedido. No modo `snapshot`, a reexecução lê os mesmos arquivos com o timestamp original. Para recuperar uma captura antiga cujas linhas já tinham sido substituídas na Silver, reexecute o Job com seu `captura_id` e o recorte original. A Gold publica o último recorte executado e identifica a captura em cada linha.

A primeira execução processou **32 arquivos**, inseriu **2.952 linhas horárias na Silver** e publicou **60 avaliações** na Gold, duas para cada dia. No replay da mesma captura, as duas Bronze inseriram **zero linhas**, o `MERGE` da Silver afetou **zero linhas** e a Gold reproduziu os indicadores. Veja os [IDs dos runs e os resultados por tarefa](evidencias/setembro-2026/README.md#execuções-no-databricks).

O output da Silver inclui `qualidade_por_regra`, com a quantidade avaliada, as violações e o tratamento de cada regra. Veja o [placar da captura de setembro](evidencias/setembro-2026/README.md#placar-de-qualidade-da-silver).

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
databricks bundle run janela_de_trabalho --profile lab --target dev --params modo=snapshot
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

O GitHub Actions roda Ruff e pytest nos pushes e pull requests para `dev` e `main`, com Python 3.10 e 3.12. Os testes locais cobrem planejamento das rodadas, validação das respostas, replay da landing e análise de decisão sobre a amostra publicada. O mínimo de cobertura dos módulos Python de extração e análise é 60%. A [matriz de aceite](specs/testes.md#critério-por-tipo-de-verificação) associa cada etapa aos testes locais e às execuções do Databricks.

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check .
uv run --locked pytest --cov
```
