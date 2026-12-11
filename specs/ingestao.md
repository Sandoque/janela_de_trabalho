# Spec da Etapa 1 — Ingestão

## Contexto

Capturar previsões GFS e reanálise ERA5 para o mesmo ponto de São Paulo (`sp`, latitude −23,55, longitude −46,63). A Landing guarda a resposta original e os metadados necessários para reproduzir a coleta. A Bronze espelha cada arquivo para leitura pelo Spark.

## Stack e artefatos

Python 3.10+, Databricks Jobs, Unity Catalog Volumes, Auto Loader e Delta. O [módulo de captura](../notebooks/janela.py) é usado pela CLI local e pelo [notebook de extração](../notebooks/01_extrair.py). O [notebook Bronze](../notebooks/02_bronze.py) é chamado em paralelo por fonte.

## 1. Planejamento das requisições

O intervalo inclui as duas datas e tem de 1 a 31 dias. As duas fontes pedem precipitação horária em milímetros e UTC.

| Fonte lógica | Endpoint e modelo | Grão do pedido | Cobertura |
| --- | --- | --- | --- |
| `previsao` | Open-Meteo Single Runs, `gfs_seamless` | Uma rodada iniciada às 00h UTC | 72 horas por rodada, da data inicial menos dois dias à data final menos um dia |
| `referencia` | Open-Meteo Historical Weather, `era5` | Um pedido por intervalo | 24 horas por dia, começando às 00h UTC da data inicial |

## 2. Contrato da Landing

Cada arquivo JSON UTF-8 representa um pedido de uma captura. O caminho é `/Volumes/<catalogo>/bronze/landing/<fonte>/<local_id>/<captura_id>/<pedido_id>.json`. O identificador do pedido tem o formato `YYYYMMDDTHHMM_<horas>h`. Um identificador de captura corresponde a uma coleta e deve ser reusado com o recorte original.

| Campos | Tipo no JSON | Regra |
| --- | --- | --- |
| `fonte`, `local_id`, `modelo`, `captura_id`, `pedido_id` | Texto | Identificam a origem lógica e o pedido |
| `rodada_utc` | Texto ISO ou nulo | Inicialização da rodada GFS em UTC. ERA5 tem valor nulo |
| `coletado_em` | Texto ISO com fuso UTC | Instante em que o corpo foi coletado. Preservado na reutilização |
| `url`, `parametros` | Texto e objeto | Endpoint e parâmetros do pedido |
| `n_horas`, `sha256`, `resposta` | Inteiro e dois textos | Cardinalidade esperada, SHA-256 do corpo UTF-8 e corpo original |

A extração exige unidade `mm`, deslocamento UTC zero, coordenadas de grade válidas e timestamps consecutivos na ordem planejada. A série de precipitação deve ter a mesma cardinalidade, com valores de chuva ausentes preservados para classificação na Silver. Cada arquivo novo é escrito primeiro em um temporário e publicado após validar a resposta.

## 3. Contrato da Bronze e reexecução

As tabelas Delta `bronze.previsao_raw` e `bronze.referencia_raw` guardam uma linha por arquivo, com `local_id STRING`, `arquivo STRING` e `registro_json STRING`. O Auto Loader usa processamento incremental com `availableNow` e checkpoint em `/Volumes/<catalogo>/bronze/estado/<fonte>/<local_id>`. Preserve o checkpoint junto com a tabela no replay.

- Em `api`, arquivos existentes compatíveis são reutilizados e só os ausentes geram chamadas. A extração tenta até três vezes nos erros transitórios tratados.
- Em `snapshot`, cada arquivo esperado precisa estar presente e compatível com o pedido, inclusive o SHA-256. Falta ou incompatibilidade encerra a tarefa. A coleta original e o `coletado_em` são preservados.

## Critérios de aceite

| ID | Resultado esperado | Verificação |
| --- | --- | --- |
| ING-01 | A virada do mês mantém as rodadas D−1 e D−2. Série fora da grade, com unidade, fuso ou coordenada inválida é rejeitada. | [Testes de planejamento e resposta](testes.md#testes-locais) |
| ING-02 | Replay reutiliza arquivos válidos com a versão original. Arquivos ausentes no modo `snapshot`, adulterados ou respostas novas incompletas causam erro. | [Testes da Landing](testes.md#testes-locais) |
| ING-03 | No recorte de referência, a carga original grava 31 arquivos GFS e 1 ERA5. O replay reutiliza os 32 e ambas as tarefas Bronze informam zero arquivos novos. | [Outputs de extração e Bronze](testes.md#execuções-no-databricks) |
