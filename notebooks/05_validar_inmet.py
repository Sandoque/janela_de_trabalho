# Databricks notebook source
import csv
import json
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path

from janela import identificador
from politicas import comparar_politicas

dbutils.widgets.text("catalogo", "janela_de_trabalho")
dbutils.widgets.text("captura_id", "setembro_2026_v1")
catalogo = identificador(dbutils.widgets.get("catalogo"))
captura_id = identificador(dbutils.widgets.get("captura_id"))

inicio, fim = date(2026, 9, 1), date(2026, 9, 30)
dias = [inicio + timedelta(days=d) for d in range((fim - inicio).days + 1)]
horas_utc = ("1200", "1300", "1400", "1500")
limiar = Decimal("2.000")
arquivo = Path(f"/Volumes/{catalogo}/bronze/landing/inmet/A701/2026-ate-2026-11-30.csv")
bruto = arquivo.read_bytes()
sha256_estacao = sha256(bruto).hexdigest()

linhas = csv.reader(StringIO(bruto.decode("cp1252")), delimiter=";")
metadados = dict(next(linhas)[:2] for _ in range(8))
if metadados.get("CODIGO (WMO):") != "A701":
    raise ValueError("O arquivo precisa ser da estação automática A701.")
cabecalho_precipitacao = ["Data", "Hora UTC", "PRECIPITAÇÃO TOTAL, HORÁRIO (mm)"]
if next(linhas)[:3] != cabecalho_precipitacao:
    raise ValueError("Cabeçalho inesperado para a precipitação horária do INMET.")

medicoes = {}
for linha in linhas:
    if not linha or not linha[0]:
        continue
    dia = date.fromisoformat(linha[0].replace("/", "-"))
    hora = linha[1].replace(" UTC", "").replace(":", "")
    if not (inicio <= dia <= fim and hora in horas_utc):
        continue
    chave = (dia, hora)
    if chave in medicoes:
        raise ValueError(f"Horário duplicado na estação: {chave}")
    valor = linha[2].strip().replace(",", ".")
    chuva = Decimal(valor) if valor else None
    if chuva is not None and (not chuva.is_finite() or chuva < 0 or chuva == 9999):
        chuva = None
    medicoes[chave] = chuva

grade = [(dia, hora, medicoes.get((dia, hora))) for dia in dias for hora in horas_utc]
spark.createDataFrame(grade, "dia DATE, hora_utc STRING, chuva_mm DECIMAL(12,3)").createOrReplaceTempView(
    "inmet_grade_validacao"
)

spark.conf.set("spark.sql.session.timeZone", "UTC")
gold = f"`{catalogo}`.gold"
spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW gold_validacao_original AS
    SELECT captura_id, dia, dias_antecedencia, prevista_mm, referencia_mm, limiar_mm,
        date_format(inicio_utc, 'HH:mm') AS inicio_utc, date_format(fim_utc, 'HH:mm') AS fim_utc
    FROM {gold}.simulacao_por_janela
    WHERE captura_id = '{captura_id}' AND local_id = 'sp' AND dia BETWEEN DATE '{inicio}' AND DATE '{fim}'
""")
checagem_gold = spark.sql(f"""
    SELECT count(*) AS linhas, count(DISTINCT dia, dias_antecedencia) AS chaves,
        count_if(NOT (limiar_mm <=> {limiar} AND inicio_utc <=> '11:00' AND fim_utc <=> '15:00')
            OR dias_antecedencia IS NULL OR dias_antecedencia NOT IN (1, 2)) AS divergencias,
        count_if(prevista_mm IS NULL OR referencia_mm IS NULL) AS lacunas
    FROM gold_validacao_original
""").first().asDict()
esperadas = 2 * len(dias)
if checagem_gold != {"linhas": esperadas, "chaves": esperadas, "divergencias": 0, "lacunas": 0}:
    raise RuntimeError(f"Gold incompatível com o recorte original: {checagem_gold}")

spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW inmet_por_turno AS
    WITH observado AS (
        SELECT dia, count(chuva_mm) AS horas_inmet_validas,
            sort_array(collect_list(CASE WHEN chuva_mm IS NULL THEN hora_utc END)) AS horas_inmet_ausentes_utc,
            IF(count(chuva_mm) = 4, sum(chuva_mm), NULL) AS inmet_mm
        FROM inmet_grade_validacao
        GROUP BY dia
    )
    SELECT o.*, d1.captura_id, 'A701' AS estacao_id, '{sha256_estacao}' AS sha256_estacao,
        cast({limiar} AS DECIMAL(12,3)) AS limiar_mm,
        d1.referencia_mm AS era5_mm, d1.prevista_mm AS gfs_d1_mm, d2.prevista_mm AS gfs_d2_mm,
        d1.referencia_mm >= {limiar} AS era5_atingiu_limiar,
        o.inmet_mm >= {limiar} AS inmet_atingiu_limiar,
        CASE WHEN o.inmet_mm IS NOT NULL THEN
            (o.inmet_mm >= {limiar}) = (d1.referencia_mm >= {limiar}) END AS fontes_concordam
    FROM observado o
    JOIN gold_validacao_original d1 ON d1.dia = o.dia AND d1.dias_antecedencia = 1
    JOIN gold_validacao_original d2 ON d2.dia = o.dia AND d2.dias_antecedencia = 2
        AND d2.referencia_mm = d1.referencia_mm
""")

spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW inmet_metricas AS
    SELECT captura_id, avaliado, referencia, count(*) AS turnos,
        sum(avaliado_mm) AS total_avaliado_mm, sum(referencia_mm) AS total_referencia_mm,
        count_if(avaliado_mm >= {limiar} AND referencia_mm >= {limiar}) AS verdadeiros_positivos,
        count_if(avaliado_mm < {limiar} AND referencia_mm < {limiar}) AS verdadeiros_negativos,
        count_if(avaliado_mm >= {limiar} AND referencia_mm < {limiar}) AS falsos_positivos,
        count_if(avaliado_mm < {limiar} AND referencia_mm >= {limiar}) AS falsos_negativos,
        round(avg(abs(avaliado_mm - referencia_mm)), 3) AS erro_absoluto_medio_mm,
        round(avg(avaliado_mm - referencia_mm), 3) AS vies_mm
    FROM inmet_por_turno t
    LATERAL VIEW STACK(5,
        'ERA5', 'INMET A701', era5_mm, inmet_mm,
        'GFS D-1', 'INMET A701', gfs_d1_mm, inmet_mm,
        'GFS D-2', 'INMET A701', gfs_d2_mm, inmet_mm,
        'GFS D-1', 'ERA5', gfs_d1_mm, era5_mm,
        'GFS D-2', 'ERA5', gfs_d2_mm, era5_mm
    ) p AS avaliado, referencia, avaliado_mm, referencia_mm
    WHERE inmet_mm IS NOT NULL
    GROUP BY captura_id, avaliado, referencia
""")

turnos = [r.asDict() for r in spark.table("inmet_por_turno").orderBy("dia").collect()]
validos = sum(t["inmet_mm"] is not None for t in turnos)
metricas = [r.asDict() for r in spark.table("inmet_metricas").orderBy("referencia", "avaliado").collect()]
if (
    len(turnos) != len(dias) or not validos or len(metricas) != 5
    or any(m["turnos"] != validos or m["turnos"] != (
        m["verdadeiros_positivos"] + m["verdadeiros_negativos"] + m["falsos_positivos"] + m["falsos_negativos"]
    ) for m in metricas)
):
    raise RuntimeError("Os resultados da validação não fecham na mesma amostra de turnos.")

cenarios = comparar_politicas(turnos, limiar)
erros_politicas = {
    (c["referencia"], c["politica"], c["falsos_positivos"], c["falsos_negativos"], c["turnos"])
    for c in cenarios if c["politica"] in ("D-1", "D-2")
}
erros_metricas = {
    (m["referencia"], m["avaliado"][4:], m["falsos_positivos"], m["falsos_negativos"], m["turnos"])
    for m in metricas if m["avaliado"].startswith("GFS ")
}
if erros_politicas != erros_metricas:
    raise RuntimeError("A simulação de custo diverge da matriz de decisões da Gold.")

spark.createDataFrame(
    [{"captura_id": captura_id, **cenario} for cenario in cenarios],
    "captura_id STRING, referencia STRING, razao_custos DECIMAL(12,3), politica STRING, "
    "turnos INT, falsos_positivos INT, falsos_negativos INT, perda_relativa DECIMAL(12,3), menor_perda BOOLEAN",
).createOrReplaceTempView("inmet_cenarios_custo")

spark.sql(f"""
    CREATE OR REPLACE TABLE {gold}.validacao_inmet_a701_por_turno USING DELTA
    COMMENT 'Novos dados observados, ERA5 e previsões originais no turno das 8h às 12h em setembro de 2026'
    AS SELECT * FROM inmet_por_turno
""")
spark.sql(f"""
    CREATE OR REPLACE TABLE {gold}.validacao_inmet_a701_metricas USING DELTA
    COMMENT 'Métricas do GFS e ERA5 sobre os mesmos turnos completos na A701, com limiar de 2 mm'
    AS SELECT * FROM inmet_metricas
""")
spark.sql(f"""
    CREATE OR REPLACE TABLE {gold}.validacao_inmet_a701_cenarios_custo USING DELTA
    COMMENT 'Perdas relativas por política, referência e razão de custos na mesma amostra pareada'
    AS SELECT * FROM inmet_cenarios_custo
""")
dbutils.notebook.exit(json.dumps({
    "estacao": metadados["ESTACAO:"],
    "sha256_estacao": sha256_estacao,
    "captura_id": captura_id,
    "turnos": turnos,
    "metricas": metricas,
    "cenarios_custo": cenarios,
}, default=str, ensure_ascii=False))
