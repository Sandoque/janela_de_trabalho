# Databricks notebook source
import json

from pyspark.sql import functions as F

from janela import MODELOS, PONTOS, identificador

dbutils.widgets.text("catalogo", "janela_de_trabalho")
dbutils.widgets.text("local_id", "sp")
dbutils.widgets.dropdown("fonte", "previsao", list(MODELOS))
catalogo = identificador(dbutils.widgets.get("catalogo"))
local_id = dbutils.widgets.get("local_id")
fonte = dbutils.widgets.get("fonte")
if local_id not in PONTOS or fonte not in MODELOS:
    raise ValueError("Fonte ou local fora do escopo do projeto.")

origem = f"/Volumes/{catalogo}/bronze/landing/{fonte}/{local_id}"
checkpoint = f"/Volumes/{catalogo}/bronze/estado/{fonte}/{local_id}"
tabela = f"`{catalogo}`.bronze.{fonte}_raw"
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {tabela} (
        local_id STRING,
        arquivo STRING,
        registro_json STRING
    ) USING DELTA
    COMMENT 'Um arquivo JSON da landing por linha, com caminho de origem'
""")

antes = spark.table(tabela).where(F.col("local_id") == local_id).count()
arquivos = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "binaryFile")
    .option("pathGlobFilter", "*.json")
    .option("recursiveFileLookup", "true")
    .load(origem)
    .select(
        F.lit(local_id).alias("local_id"),
        F.col("_metadata.file_path").alias("arquivo"),
        F.decode("content", "UTF-8").alias("registro_json"),
    )
)
gravacao = (
    arquivos.writeStream
    .option("checkpointLocation", checkpoint)
    .trigger(availableNow=True)
    .toTable(tabela)
)
gravacao.awaitTermination()
total = spark.table(tabela).where(F.col("local_id") == local_id).count()
resultado = json.dumps({"fonte": fonte, "novos": total - antes, "total": total})
print(resultado)
dbutils.notebook.exit(resultado)
