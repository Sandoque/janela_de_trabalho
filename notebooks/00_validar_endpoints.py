# Databricks notebook source
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen


base = {"latitude": -23.55, "longitude": -46.63, "hourly": "precipitation", "timezone": "GMT"}
consultas = {
    "previsao": (
        "https://single-runs-api.open-meteo.com/v1/forecast",
        {"models": "gfs_seamless", "run": "2026-09-13T00:00", "forecast_hours": 72},
    ),
    "referencia": (
        "https://archive-api.open-meteo.com/v1/archive",
        {"models": "era5", "start_date": "2026-09-14", "end_date": "2026-09-15"},
    ),
}

resultados = {}
for fonte, (url, params) in consultas.items():
    try:
        with urlopen(f"{url}?{urlencode(base | params)}", timeout=20) as resposta:
            payload = json.load(resposta)
        horarios = payload["hourly"]["time"]
        valores = payload["hourly"]["precipitation"]
        unidade = payload["hourly_units"]["precipitation"]
        total = sum(valor is not None for valor in valores)
        if len(horarios) != len(valores) or unidade != "mm" or total == 0:
            raise ValueError("Série incompatível: timestamps, unidade ou valores ausentes")
        resultados[fonte] = {"host": urlsplit(url).hostname, "horas": len(horarios), "validas": total, "unidade": unidade}
    except (OSError, KeyError, TypeError, ValueError) as exc:
        resultados[fonte] = {"host": urlsplit(url).hostname, "erro": f"{type(exc).__name__}: {exc}"}

print(json.dumps(resultados, ensure_ascii=False))
if any("erro" in resultado for resultado in resultados.values()):
    raise RuntimeError("Falha na origem externa. Consulte os resultados das duas sondagens acima.")

dbutils.notebook.exit(json.dumps(resultados, ensure_ascii=False))
