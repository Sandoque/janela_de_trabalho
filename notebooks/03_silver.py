# Databricks notebook source
import json

from pyspark.sql import functions as F

from janela import MODELOS, identificador, planejar

dbutils.widgets.text("catalogo", "janela_de_trabalho")
dbutils.widgets.text("local_id", "sp")
dbutils.widgets.text("data_inicio", "2026-09-01")
dbutils.widgets.text("data_fim", "2026-09-30")
dbutils.widgets.text("captura_id", "setembro_2026_v1")

catalogo = identificador(dbutils.widgets.get("catalogo"))
local_id = dbutils.widgets.get("local_id")
captura_id = identificador(dbutils.widgets.get("captura_id"))
pedidos = planejar(local_id, dbutils.widgets.get("data_inicio"), dbutils.widgets.get("data_fim"))
spark.conf.set("spark.sql.session.timeZone", "UTC")

formato_captura = """
    fonte STRING, local_id STRING, modelo STRING, captura_id STRING, pedido_id STRING,
    rodada_utc STRING, coletado_em STRING, n_horas INT, sha256 STRING, resposta STRING
"""
formato_resposta = """
    latitude DOUBLE, longitude DOUBLE, utc_offset_seconds INT,
    hourly_units STRUCT<precipitation:STRING>,
    hourly STRUCT<time:ARRAY<STRING>, precipitation:ARRAY<DOUBLE>>
"""


def ler_bronze(fonte):
    return (
        spark.table(f"`{catalogo}`.bronze.{fonte}_raw")
        .where(F.col("local_id") == local_id)
        .select("arquivo", F.lit(fonte).alias("fonte_bronze"), F.from_json("registro_json", formato_captura).alias("captura"))
        .select("arquivo", "fonte_bronze", "captura.*")
        .where(F.col("captura_id") == captura_id)
    )


esperados = spark.createDataFrame(
    [
        (p.fonte, p.id, MODELOS[p.fonte], p.rodada, p.primeiro_horario.isoformat(timespec="minutes"), p.horas)
        for p in pedidos
    ],
    "fonte_bronze STRING, pedido_id STRING, modelo_esperado STRING, rodada_esperada STRING, "
    "primeiro_esperado STRING, horas_esperadas INT",
)
capturas = (
    ler_bronze("previsao").unionByName(ler_bronze("referencia"))
    .join(esperados, ["fonte_bronze", "pedido_id"], "inner")
    .withColumn("dados", F.from_json("resposta", formato_resposta))
    .withColumn("versao", F.expr("try_cast(coletado_em AS TIMESTAMP)"))
)
valida = (
    F.col("fonte").eqNullSafe(F.col("fonte_bronze"))
    & F.col("local_id").eqNullSafe(F.lit(local_id))
    & F.col("modelo").eqNullSafe(F.col("modelo_esperado"))
    & F.col("rodada_utc").eqNullSafe(F.col("rodada_esperada"))
    & F.col("versao").isNotNull()
    & F.col("sha256").eqNullSafe(F.sha2("resposta", 256))
    & F.col("n_horas").eqNullSafe(F.col("horas_esperadas"))
    & F.size("dados.hourly.precipitation").eqNullSafe(F.col("horas_esperadas"))
    & F.col("dados.utc_offset_seconds").eqNullSafe(F.lit(0))
    & F.col("dados.hourly_units.precipitation").eqNullSafe(F.lit("mm"))
    & F.col("dados.hourly.time").eqNullSafe(F.expr("""
        transform(sequence(0, horas_esperadas - 1), h ->
            date_format(timestampadd(HOUR, h, cast(primeiro_esperado AS TIMESTAMP)), "yyyy-MM-dd'T'HH:mm"))
    """))
)
placar_capturas = capturas.agg(
    F.count("*").alias("arquivos"),
    F.countDistinct("fonte_bronze", "pedido_id").alias("pedidos_distintos"),
    F.count_if(~valida).alias("capturas_invalidas"),
).first().asDict()
print(json.dumps(placar_capturas))
if (
    placar_capturas["capturas_invalidas"]
    or placar_capturas["arquivos"] != len(pedidos)
    or placar_capturas["pedidos_distintos"] != len(pedidos)
):
    raise RuntimeError(f"Landing e Bronze divergentes. Esperava {len(pedidos)} pedidos únicos e completos.")

series = capturas.select(
    "fonte", "local_id", "modelo", "captura_id", "arquivo",
    F.to_timestamp("rodada_utc").alias("rodada_utc"),
    F.col("versao").alias("coletado_em"),
    F.col("dados.latitude").alias("latitude_grade"),
    F.col("dados.longitude").alias("longitude_grade"),
    F.col("dados.hourly.time").alias("horarios"),
    F.col("dados.hourly.precipitation").alias("valores"),
)
horas = series.withColumn("hora", F.explode(F.arrays_zip("horarios", "valores")))
valor = F.col("hora.valores")
qualidade = (
    F.when(valor.isNull(), "AUSENTE")
    .when(F.isnan(valor) | (valor < 0) | F.expr("try_cast(hora.valores AS DECIMAL(12,3)) IS NULL"), "INVALIDA")
    .otherwise("OK")
)
horas = horas.select(
    "fonte", "local_id", "modelo", "rodada_utc",
    F.to_timestamp("hora.horarios").alias("hora_valida_utc"),
    F.when(qualidade == "OK", F.expr("try_cast(hora.valores AS DECIMAL(12,3))")).alias("precipitacao_mm"),
    qualidade.alias("qualidade"),
    "latitude_grade", "longitude_grade", "captura_id", "coletado_em", "arquivo",
)
placar_horas = {
    linha.fonte: {"total": linha.total, "ausentes": linha.ausentes, "invalidas": linha.invalidas}
    for linha in horas.groupBy("fonte").agg(
        F.count("*").alias("total"),
        F.count_if(F.col("qualidade") == "AUSENTE").alias("ausentes"),
        F.count_if(F.col("qualidade") == "INVALIDA").alias("invalidas"),
    ).collect()
}
esperado = {fonte: sum(p.horas for p in pedidos if p.fonte == fonte) for fonte in MODELOS}
duplicadas = horas.groupBy("fonte", "local_id", "modelo", "rodada_utc", "hora_valida_utc").count().where("count > 1").count()
print(json.dumps({"horas": placar_horas, "esperado": esperado, "chaves_duplicadas": duplicadas}))
if duplicadas or {fonte: dados["total"] for fonte, dados in placar_horas.items()} != esperado:
    raise RuntimeError("A Silver diverge da Bronze na expansão ou na unicidade das horas.")

tabela = f"`{catalogo}`.silver.precipitacao_horaria"
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {tabela} (
        fonte STRING NOT NULL COMMENT 'previsao ou referencia',
        local_id STRING NOT NULL COMMENT 'Ponto solicitado. As coordenadas de grade vêm na resposta',
        modelo STRING NOT NULL COMMENT 'Modelo da previsão ou produto de reanálise',
        rodada_utc TIMESTAMP COMMENT 'Inicialização do modelo em UTC. Nula para a reanálise',
        hora_valida_utc TIMESTAMP NOT NULL COMMENT 'Fim da hora em que a precipitação acumulou',
        precipitacao_mm DECIMAL(12,3) COMMENT 'Precipitação da hora anterior em mm. Nula se ausente ou inválida',
        qualidade STRING NOT NULL COMMENT 'OK, AUSENTE ou INVALIDA',
        latitude_grade DOUBLE COMMENT 'Latitude devolvida pela API',
        longitude_grade DOUBLE COMMENT 'Longitude devolvida pela API',
        captura_id STRING NOT NULL COMMENT 'Identificador imutável da captura de origem',
        coletado_em TIMESTAMP NOT NULL COMMENT 'Versão por horário de captura da resposta em UTC',
        arquivo STRING NOT NULL COMMENT 'Arquivo da Bronze que sustenta a linha'
    ) USING DELTA
    COMMENT 'Uma hora por fonte, local, modelo e rodada, quando aplicável'
""")
horas.createOrReplaceTempView("silver_carga")
alteracoes = spark.sql(f"""
    MERGE INTO {tabela} AS atual
    USING silver_carga AS nova
    ON atual.fonte = nova.fonte
        AND atual.local_id = nova.local_id
        AND atual.modelo = nova.modelo
        AND atual.rodada_utc <=> nova.rodada_utc
        AND atual.hora_valida_utc = nova.hora_valida_utc
    WHEN MATCHED AND nova.coletado_em > atual.coletado_em THEN UPDATE SET *
    WHEN NOT MATCHED THEN INSERT *
""").first().asDict()
resultado = json.dumps({"capturas": placar_capturas, "horas": placar_horas, "merge": alteracoes})
print(resultado)
dbutils.notebook.exit(resultado)
