"""Parâmetros, extração e contrato da landing do Janela de Trabalho."""

import argparse
import hashlib
import json
import math
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from datetime import time as hora
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

FUSO = "America/Sao_Paulo"
PONTOS = {"sp": (-23.55, -46.63)}
MODELOS = {"previsao": "gfs_seamless", "referencia": "era5"}
ENDPOINTS = {
    "previsao": "https://single-runs-api.open-meteo.com/v1/forecast",
    "referencia": "https://archive-api.open-meteo.com/v1/archive",
}
PRAZOS = (1, 2)
FORMATO_HORA = "%Y-%m-%dT%H:%M"


def identificador(valor):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", valor):
        raise ValueError(f"Identificador inválido: {valor!r}")
    return valor


def sha256(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Pedido:
    fonte: str
    local_id: str
    primeiro_horario: datetime
    horas: int

    @property
    def id(self):
        return f"{self.primeiro_horario:%Y%m%dT%H%M}_{self.horas}h"

    @property
    def rodada(self):
        if self.fonte == "previsao":
            return self.primeiro_horario.strftime(FORMATO_HORA)
        return None

    def parametros(self):
        latitude, longitude = PONTOS[self.local_id]
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "precipitation",
            "timezone": "GMT",
            "precipitation_unit": "mm",
            "models": MODELOS[self.fonte],
        }
        if self.fonte == "previsao":
            return params | {"run": self.rodada, "forecast_hours": self.horas}
        ultimo = self.primeiro_horario + timedelta(hours=self.horas - 1)
        return params | {
            "start_date": self.primeiro_horario.date().isoformat(),
            "end_date": ultimo.date().isoformat(),
        }


def planejar(local_id, data_inicio, data_fim):
    if local_id not in PONTOS:
        raise ValueError(f"Local desconhecido: {local_id!r}. Escolha entre {list(PONTOS)}.")
    inicio, fim = date.fromisoformat(data_inicio), date.fromisoformat(data_fim)
    if not 0 <= (fim - inicio).days < 31:
        raise ValueError("Use um intervalo inclusivo de 1 a 31 dias.")
    primeira_rodada = inicio - timedelta(days=max(PRAZOS))
    ultima_rodada = fim - timedelta(days=min(PRAZOS))
    previsoes = [
        Pedido("previsao", local_id, datetime.combine(primeira_rodada + timedelta(days=d), hora()), 72)
        for d in range((ultima_rodada - primeira_rodada).days + 1)
    ]
    referencia = Pedido("referencia", local_id, datetime.combine(inicio, hora()), ((fim - inicio).days + 1) * 24)
    return [*previsoes, referencia]


def baixar(pedido):
    url = f"{ENDPOINTS[pedido.fonte]}?{urlencode(pedido.parametros())}"
    for tentativa in range(3):
        try:
            with urlopen(url, timeout=25) as resposta:
                return resposta.read().decode("utf-8")
        except (URLError, TimeoutError) as erro:
            if isinstance(erro, HTTPError) and erro.code not in {429, 500, 502, 503, 504}:
                raise
            if tentativa == 2:
                raise
            time.sleep(2 ** tentativa)


def conferir_resposta(corpo, pedido):
    dados = json.loads(corpo)
    horarios = dados["hourly"]["time"]
    valores = dados["hourly"]["precipitation"]
    esperados = [
        (pedido.primeiro_horario + timedelta(hours=offset)).strftime(FORMATO_HORA)
        for offset in range(pedido.horas)
    ]
    if dados["hourly_units"]["precipitation"] != "mm" or dados["utc_offset_seconds"] != 0:
        raise ValueError(f"{pedido.fonte}/{pedido.id}: esperava milímetros e horários UTC.")
    if horarios != esperados or len(valores) != len(esperados):
        raise ValueError(f"{pedido.fonte}/{pedido.id}: série diferente da cobertura pedida.")
    for coordenada, limite in (("latitude", 90), ("longitude", 180)):
        valor = dados[coordenada]
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or abs(valor) > limite:
            raise ValueError(f"{pedido.fonte}/{pedido.id}: coordenada de grade inválida.")
    return len(horarios)


def caminho_captura(raiz, pedido, captura_id):
    return raiz / pedido.fonte / pedido.local_id / captura_id / f"{pedido.id}.json"


def capturar(pedido, raiz, captura_id, modo):
    caminho = caminho_captura(raiz, pedido, captura_id)
    if caminho.is_file():
        registro = json.loads(caminho.read_text(encoding="utf-8"))
        chaves = (registro["fonte"], registro["local_id"], registro["captura_id"], registro["pedido_id"])
        corpo = registro["resposta"]
        if (
            chaves != (pedido.fonte, pedido.local_id, captura_id, pedido.id)
            or registro["url"] != ENDPOINTS[pedido.fonte]
            or registro["parametros"] != pedido.parametros()
            or registro["rodada_utc"] != pedido.rodada
            or registro["sha256"] != sha256(corpo)
            or registro["n_horas"] != conferir_resposta(corpo, pedido)
        ):
            raise ValueError(f"Captura incompatível com o pedido: {caminho}")
        return "reutilizados", registro["n_horas"]
    if modo == "snapshot":
        raise FileNotFoundError(f"Captura ausente no volume: {caminho}")

    corpo = baixar(pedido)
    n_horas = conferir_resposta(corpo, pedido)
    registro = {
        "fonte": pedido.fonte,
        "local_id": pedido.local_id,
        "modelo": MODELOS[pedido.fonte],
        "captura_id": captura_id,
        "pedido_id": pedido.id,
        "rodada_utc": pedido.rodada,
        "coletado_em": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        "url": ENDPOINTS[pedido.fonte],
        "parametros": pedido.parametros(),
        "n_horas": n_horas,
        "sha256": sha256(corpo),
        "resposta": corpo,
    }
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=caminho.parent, suffix=".tmp", delete=False) as arquivo:
        temporario = Path(arquivo.name)
    try:
        temporario.write_text(json.dumps(registro, ensure_ascii=False), encoding="utf-8")
        temporario.replace(caminho)
    finally:
        temporario.unlink(missing_ok=True)
    return "novos", n_horas


def extrair(local_id, data_inicio, data_fim, captura_id, raiz, modo):
    identificador(captura_id)
    if modo not in {"api", "snapshot"}:
        raise ValueError("O modo de extração deve ser api ou snapshot.")
    placar = {fonte: {"novos": 0, "reutilizados": 0, "horas": 0} for fonte in MODELOS}
    for pedido in planejar(local_id, data_inicio, data_fim):
        acao, horas = capturar(pedido, Path(raiz), captura_id, modo)
        placar[pedido.fonte][acao] += 1
        placar[pedido.fonte]["horas"] += horas
    return placar


def main():
    parser = argparse.ArgumentParser(description="Gerar um snapshot local do Open-Meteo.")
    parser.add_argument("--local", default="sp")
    parser.add_argument("--inicio", default="2026-09-01")
    parser.add_argument("--fim", default="2026-09-30")
    parser.add_argument("--captura", default="setembro_2026_v1")
    parser.add_argument("--saida", type=Path, default=Path("snapshots"))
    args = parser.parse_args()
    print(json.dumps(extrair(args.local, args.inicio, args.fim, args.captura, args.saida, "api"), ensure_ascii=False))


if __name__ == "__main__":
    main()
