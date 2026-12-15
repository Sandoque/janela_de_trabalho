# Janela de Trabalho — previsão de chuva para planejar serviços externos

[![CI · Testes e Qualidade de Código](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/Sandoque/janela_de_trabalho/actions/workflows/ci.yml)

**Para um serviço ao ar livre, vale decidir na véspera (D−1) ou dois dias antes (D−2)?** O Job simula manter ou reagendar um turno com previsões GFS no Databricks Free Edition. A avaliação usa ERA5 e chuva observada pelo INMET A701.

[Requisitos e evidências](#requisitos-e-evidências) · [Reproduzir](#reproduza-a-análise-sem-databricks) · [Painel](#painel-do-databricks)

## Decisões de dados

Open-Meteo → Landing JSON → Bronze com Auto Loader → Silver Delta → Gold. A validação com INMET roda depois do Job e alimenta o painel.

| Decisão | Regra do pipeline |
| --- | --- |
| **Grão** | A Landing guarda um arquivo por requisição e a Bronze, uma linha por arquivo. A Silver tem uma linha por hora da série. A Gold tem uma avaliação por turno e prazo e um resumo por prazo no recorte publicado. |
| **Chave** | Na Silver, `captura_id`, `fonte`, `local_id`, `modelo`, `rodada_utc` e `hora_valida_utc`. A rodada é nula no ERA5. Na avaliação Gold, `captura_id`, `local_id`, `dia` e `dias_antecedencia`. |
| **Versão** | `coletado_em` é a hora UTC da coleta na Landing. O `MERGE` atualiza uma chave apenas se a versão recebida for mais recente. O replay `snapshot` preserva a versão original. |
| **Escopo** | Captura `setembro_2026_v1`, São Paulo (`sp`), de 1 a 30/09/2026, turno das 8h às 12h em `America/Sao_Paulo`. Reagendar se a previsão somar **2 mm ou mais** no turno. A Gold publica o último recorte executado. A comparação INMET × ERA5 usa as mesmas **29 datas completas**. |

**Computação.** O [bundle](databricks.yml) define `performance_target: STANDARD`. A carga histórica roda em lote e pode aguardar a inicialização do serverless. [Modos de execução do Databricks](https://docs.databricks.com/aws/en/compute/serverless/performance-modes)

## Requisitos e evidências

| Requisito do curso | Como conferir |
| --- | --- |
| **1. Unity Catalog** | Catálogo `janela_de_trabalho`, schemas `bronze`, `silver` e `gold` e volume `bronze.landing`. [Criação dos objetos](notebooks/01_extrair.py) |
| **2. Extração** | A extração confere a grade de horas, a unidade e a contagem de valores retornados. Na carga original, foram **31 arquivos GFS e 1 ERA5**. [Contagens das execuções](evidencias/setembro-2026/README.md#execuções-no-databricks) |
| **3. Bronze parametrizada** | As duas tarefas Bronze usam o mesmo notebook. O widget `fonte` define a pasta de entrada, a tabela e o checkpoint. [Notebook Bronze](notebooks/02_bronze.py) |
| **4. Contrato e reexecução da Silver** | Schema explícito, comentários nas colunas e `MERGE` por chave e versão. A carga inseriu **2.952 linhas** e o replay afetou **zero**. [Contrato](specs/transformacao.md) · [Contagens](evidencias/setembro-2026/README.md#execuções-no-databricks) |
| **5. Qualidade da Silver** | **12 regras** com contagem e tratamento. As 31 horas GFS sem valor ficaram marcadas como `AUSENTE`. As demais regras tiveram zero violações. [Placar por regra](evidencias/setembro-2026/README.md#placar-de-qualidade-da-silver) |
| **6. Gold** | `simulacao_por_janela` e `desempenho_por_prazo` são recriadas com comentários. A soma da precipitação foi reconciliada com a Silver. [Reconciliação por prazo](evidencias/setembro-2026/README.md#reconciliação-da-gold) |
| **7. GitHub e Git Folder** | [Branches `dev` e `main`](https://github.com/Sandoque/janela_de_trabalho/branches), [histórico por etapa](https://github.com/Sandoque/janela_de_trabalho/commits/main/) e Git Folder vinculado ao repositório. |
| **8. Job implantado** | Parâmetros de Job e de tarefa e dependências em [databricks.yml](databricks.yml). O replay `256938091558047` rodou em `STANDARD` com **5 de 5 tarefas verdes**. [Evidência do replay](evidencias/setembro-2026/README.md#replay-em-standard) |
| **9. README** | A pergunta, o fluxo e as decisões de grão, chave, versão e escopo estão nesta página. |
| **10. Chave de API** | Os endpoints públicos do Open-Meteo usados no projeto dispensam chave. [Código da extração](notebooks/janela.py) |

Na execução de CI registrada com as evidências do replay passaram **20 testes**, com **84,38% de cobertura**. [CI](https://github.com/Sandoque/janela_de_trabalho/actions/runs/48782770446) · [Specs e critérios de aceite](specs/README.md)

## Reproduza a análise sem Databricks

Na raiz do repositório, com Python 3.10 ou superior, execute a comparação sobre o CSV versionado.

```powershell
python notebooks/politicas.py evidencias/setembro-2026/turnos.csv
```

## Como executar no Databricks Free Edition

Use o Databricks CLI autenticado e um SQL Warehouse disponível. Com os parâmetros padrão, o Job coleta a captura de setembro.

```powershell
databricks auth login --profile lab
databricks bundle validate --profile lab --target dev --strict
databricks bundle deploy --profile lab --target dev
databricks bundle run janela_de_trabalho --profile lab --target dev
```

Com a Landing já preenchida, repita a mesma captura usando `--params 'modo=snapshot,captura_id=setembro_2026_v1'` no comando `bundle run`. [Captura local, INMET e consultas de verificação](evidencias/setembro-2026/README.md#reprodução-no-databricks)

## Painel do Databricks

Em **11/09**, D−1 previa **2,3 mm** e indicava reagendar. Pelo ERA5 (**0,0 mm**), foi falso alarme. Pelo INMET (**2,8 mm**), foi acerto. As referências discordaram em **4 dos 29 turnos comparáveis**.

Se perder um turno custa o dobro de reagendar em vão, **D−1 e D−2 empatam com o INMET**. Com o ERA5, **sempre manter** tem a menor perda simulada. Os custos são hipóteses para o recorte de setembro. [Comparação completa e demais prints](evidencias/setembro-2026/README.md#resultados-da-comparação)

![Painel do Databricks com 29 turnos comparáveis, quatro divergências e resultados por prazo](evidencias/setembro-2026/imagens/dashboard-visao-geral.png)
