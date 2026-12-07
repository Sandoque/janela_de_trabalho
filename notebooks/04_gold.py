# Databricks notebook source
import json
from datetime import date
from decimal import Decimal, InvalidOperation

from janela import FUSO, MODELOS, identificador, planejar

dbutils.widgets.text("catalogo", "janela_de_trabalho")
dbutils.widgets.text("local_id", "sp")
dbutils.widgets.text("data_inicio", "2026-09-01")
dbutils.widgets.text("data_fim", "2026-09-30")
dbutils.widgets.text("limiar_mm", "2.000")

catalogo = identificador(dbutils.widgets.get("catalogo"))
local_id = dbutils.widgets.get("local_id")
inicio = date.fromisoformat(dbutils.widgets.get("data_inicio"))
fim = date.fromisoformat(dbutils.widgets.get("data_fim"))
planejar(local_id, inicio.isoformat(), fim.isoformat())
try:
    limiar = Decimal(dbutils.widgets.get("limiar_mm"))
    if not limiar.is_finite() or not 0 < limiar <= 1000 or limiar != limiar.quantize(Decimal("0.001")):
        raise ValueError
except (InvalidOperation, ValueError) as erro:
    raise ValueError("O limiar deve estar entre 0,001 e 1000 mm, com até três casas decimais.") from erro
limiar_sql = f"{limiar:.3f}"
spark.conf.set("spark.sql.session.timeZone", "UTC")

silver = f"`{catalogo}`.silver.precipitacao_horaria"
gold = f"`{catalogo}`.gold"
spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW janelas_planejadas AS
    WITH agenda AS (
        SELECT explode(sequence(DATE '{inicio}', DATE '{fim}', INTERVAL 1 DAY)) AS dia
    ), prazos AS (
        SELECT * FROM VALUES (1), (2) AS p(dias_antecedencia)
    ), horarios AS (
        SELECT dia, dias_antecedencia,
            to_utc_timestamp(to_timestamp(concat(dia, ' 08:00:00')), '{FUSO}') AS inicio_utc,
            to_utc_timestamp(to_timestamp(concat(dia, ' 12:00:00')), '{FUSO}') AS fim_utc,
            to_utc_timestamp(to_timestamp(concat(date_sub(dia, dias_antecedencia), ' 08:00:00')), '{FUSO}')
                AS decisao_utc,
            cast(date_sub(dia, dias_antecedencia) AS TIMESTAMP) AS rodada_utc
        FROM agenda CROSS JOIN prazos
    )
    SELECT *, explode(sequence(inicio_utc + INTERVAL 1 HOUR, fim_utc, INTERVAL 1 HOUR)) AS hora_valida_utc
    FROM horarios
""")
spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW janelas_horarias AS
    SELECT j.*, prev.precipitacao_mm AS prevista_mm, ref.precipitacao_mm AS referencia_mm
    FROM janelas_planejadas j
    LEFT JOIN {silver} prev
        ON prev.fonte = 'previsao' AND prev.local_id = '{local_id}'
        AND prev.modelo = '{MODELOS["previsao"]}' AND prev.rodada_utc = j.rodada_utc
        AND prev.hora_valida_utc = j.hora_valida_utc AND prev.qualidade = 'OK'
    LEFT JOIN {silver} ref
        ON ref.fonte = 'referencia' AND ref.local_id = '{local_id}'
        AND ref.modelo = '{MODELOS["referencia"]}' AND ref.rodada_utc IS NULL
        AND ref.hora_valida_utc = j.hora_valida_utc AND ref.qualidade = 'OK'
""")
spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW janelas_simuladas AS
    WITH acumulados AS (
        SELECT dia, dias_antecedencia, inicio_utc, fim_utc, decisao_utc, rodada_utc,
            count(prevista_mm) AS horas_previsao,
            count(referencia_mm) AS horas_referencia,
            IF(count(prevista_mm) = 4, sum(prevista_mm), NULL) AS prevista_mm,
            IF(count(referencia_mm) = 4, sum(referencia_mm), NULL) AS referencia_mm
        FROM janelas_horarias
        GROUP BY dia, dias_antecedencia, inicio_utc, fim_utc, decisao_utc, rodada_utc
    ), classificadas AS (
        SELECT *, cast({limiar_sql} AS DECIMAL(12,3)) AS limiar_mm,
            CASE
                WHEN prevista_mm IS NULL OR referencia_mm IS NULL THEN 'SEM_COBERTURA'
                WHEN prevista_mm >= {limiar_sql} AND referencia_mm >= {limiar_sql} THEN 'ACERTO_REAGENDAR'
                WHEN prevista_mm >= {limiar_sql} THEN 'REAGENDAMENTO_DESNECESSARIO'
                WHEN referencia_mm >= {limiar_sql} THEN 'JANELA_MANTIDA_ACIMA_LIMIAR'
                ELSE 'ACERTO_MANTER'
            END AS resultado
        FROM acumulados
    )
    SELECT '{local_id}' AS local_id, *,
        count_if(resultado <> 'SEM_COBERTURA') OVER (PARTITION BY dia) = 2 AS comparavel
    FROM classificadas
""")
spark.sql("""
    CREATE OR REPLACE TEMP VIEW janelas_metricas AS
    SELECT local_id, dias_antecedencia, limiar_mm, min(dia) AS data_inicio, max(dia) AS data_fim,
        count(*) AS janelas_planejadas,
        count_if(resultado <> 'SEM_COBERTURA') AS janelas_completas,
        count_if(resultado = 'SEM_COBERTURA') AS janelas_incompletas,
        count_if(comparavel) AS janelas_comparaveis,
        count_if(comparavel AND resultado = 'ACERTO_REAGENDAR') AS acertos_reagendar,
        count_if(comparavel AND resultado = 'ACERTO_MANTER') AS acertos_manter,
        count_if(comparavel AND resultado = 'REAGENDAMENTO_DESNECESSARIO') AS reagendamentos_desnecessarios,
        count_if(comparavel AND resultado = 'JANELA_MANTIDA_ACIMA_LIMIAR') AS janelas_mantidas_acima_limiar,
        round(avg(abs(prevista_mm - referencia_mm)) FILTER (WHERE comparavel), 3) AS erro_absoluto_medio_mm,
        round(avg(prevista_mm - referencia_mm) FILTER (WHERE comparavel), 3) AS vies_mm,
        sum(prevista_mm) FILTER (WHERE comparavel) AS soma_prevista_mm,
        sum(referencia_mm) FILTER (WHERE comparavel) AS soma_referencia_mm
    FROM janelas_simuladas
    GROUP BY local_id, dias_antecedencia, limiar_mm
""")

esperadas = 2 * ((fim - inicio).days + 1)
checagem_janelas = spark.sql("""
    SELECT count(*) AS janelas, count(DISTINCT dia, dias_antecedencia) AS chaves,
        count_if(rodada_utc >= decisao_utc) AS rodadas_futuras,
        count_if(NOT (horas_previsao BETWEEN 0 AND 4 AND horas_referencia BETWEEN 0 AND 4)) AS horas_invalidas
    FROM janelas_simuladas
""").first().asDict()
checagem_horas = spark.table("janelas_horarias").count()
if checagem_horas != 4 * esperadas or checagem_janelas != {
    "janelas": esperadas, "chaves": esperadas, "rodadas_futuras": 0, "horas_invalidas": 0,
}:
    raise RuntimeError(f"Grade ou janelas inconsistentes: {checagem_janelas}, horas={checagem_horas}")

checagem_metricas = spark.sql("""
    WITH desde_silver AS (
        SELECT h.dias_antecedencia, sum(h.prevista_mm) AS soma_prevista,
            sum(h.referencia_mm) AS soma_referencia
        FROM janelas_horarias h
        JOIN (SELECT DISTINCT dia FROM janelas_simuladas WHERE comparavel) dias USING (dia)
        GROUP BY h.dias_antecedencia
    )
    SELECT m.*, s.soma_prevista, s.soma_referencia
    FROM janelas_metricas m
    LEFT JOIN desde_silver s USING (dias_antecedencia)
    ORDER BY m.dias_antecedencia
""").collect()
comparaveis = {linha.janelas_comparaveis for linha in checagem_metricas}
if len(checagem_metricas) != 2 or len(comparaveis) != 1 or comparaveis == {0}:
    raise RuntimeError("Os prazos precisam compartilhar pelo menos uma janela completa.")
for linha in checagem_metricas:
    classificadas = linha.acertos_manter + linha.acertos_reagendar
    classificadas += linha.reagendamentos_desnecessarios + linha.janelas_mantidas_acima_limiar
    if (
        linha.janelas_completas + linha.janelas_incompletas != linha.janelas_planejadas
        or classificadas != linha.janelas_comparaveis
        or linha.soma_prevista_mm != linha.soma_prevista
        or linha.soma_referencia_mm != linha.soma_referencia
    ):
        raise RuntimeError(f"Métricas divergentes para D-{linha.dias_antecedencia}.")

spark.sql(f"""
    CREATE OR REPLACE TABLE {gold}.simulacao_por_janela USING DELTA
    COMMENT 'Um turno por local, data e prazo, com cobertura, previsão, reanálise e decisão simulada'
    AS SELECT * FROM janelas_simuladas
""")
spark.sql(f"""
    CREATE OR REPLACE TABLE {gold}.desempenho_por_prazo USING DELTA
    COMMENT 'Cobertura e desempenho por prazo em um recorte de datas, sobre a mesma amostra comparável'
    AS SELECT * FROM janelas_metricas
""")
resultado = json.dumps(
    {"janelas": checagem_janelas["janelas"], "horas_conferidas": checagem_horas,
     "metricas": [linha.asDict() for linha in checagem_metricas]},
    default=str,
)
print(resultado)
dbutils.notebook.exit(resultado)
