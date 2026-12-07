# Databricks notebook source
import json
from pathlib import Path

from janela import extrair, identificador

dbutils.widgets.text("catalogo", "janela_de_trabalho")
dbutils.widgets.text("local_id", "sp")
dbutils.widgets.text("data_inicio", "2026-09-01")
dbutils.widgets.text("data_fim", "2026-09-30")
dbutils.widgets.text("captura_id", "setembro_2026_v1")
dbutils.widgets.dropdown("modo", "api", ["api", "snapshot"])

catalogo = identificador(dbutils.widgets.get("catalogo"))
spark.sql(f"CREATE CATALOG IF NOT EXISTS `{catalogo}` COMMENT 'Janela de Trabalho'")
for camada in ("bronze", "silver", "gold"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalogo}`.`{camada}`")
spark.sql(f"CREATE VOLUME IF NOT EXISTS `{catalogo}`.bronze.landing")
spark.sql(f"CREATE VOLUME IF NOT EXISTS `{catalogo}`.bronze.estado")

placar = extrair(
    dbutils.widgets.get("local_id"),
    dbutils.widgets.get("data_inicio"),
    dbutils.widgets.get("data_fim"),
    dbutils.widgets.get("captura_id"),
    Path(f"/Volumes/{catalogo}/bronze/landing"),
    dbutils.widgets.get("modo"),
)
resultado = json.dumps(placar, ensure_ascii=False)
print(resultado)
dbutils.notebook.exit(resultado)
