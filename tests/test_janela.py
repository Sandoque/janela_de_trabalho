import json
from datetime import datetime, timedelta
from io import BytesIO
from unittest.mock import Mock, call
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

import janela


def resposta_horaria(pedido):
    return {
        "latitude": -23.55,
        "longitude": -46.63,
        "utc_offset_seconds": 0,
        "hourly_units": {"precipitation": "mm"},
        "hourly": {
            "time": [
                (pedido.primeiro_horario + timedelta(hours=hora)).strftime(janela.FORMATO_HORA)
                for hora in range(pedido.horas)
            ],
            "precipitation": [None, 0.0] + [0.1] * (pedido.horas - 2),
        },
    }


@pytest.fixture
def pedido():
    return janela.planejar("sp", "2026-09-14", "2026-09-14")[0]


@pytest.fixture
def baixar_simulado(monkeypatch):
    baixar = Mock(side_effect=lambda pedido: json.dumps(resposta_horaria(pedido)))
    monkeypatch.setattr(janela, "baixar", baixar)
    return baixar


def test_planeja_rodadas_d1_e_d2_na_virada_do_mes():
    *previsoes, referencia = janela.planejar("sp", "2026-09-01", "2026-09-30")

    assert len(previsoes) == 31
    assert previsoes[0].rodada == "2026-08-30T00:00"
    assert previsoes[-1].rodada == "2026-09-29T00:00"
    assert sum(pedido.horas for pedido in previsoes) == 2232
    # A rodada mais antiga ainda precisa cobrir o fim do primeiro turno em São Paulo.
    assert datetime(2026, 9, 1, 15) < previsoes[0].primeiro_horario + timedelta(hours=previsoes[0].horas)
    assert referencia.rodada is None
    assert referencia.horas == 720
    assert referencia.parametros()["start_date"] == "2026-09-01"
    assert referencia.parametros()["end_date"] == "2026-09-30"


@pytest.mark.parametrize(
    ("local", "inicio", "fim", "mensagem"),
    [
        ("rj", "2026-09-01", "2026-09-01", "Local desconhecido"),
        ("sp", "2026-09-02", "2026-09-01", "intervalo inclusivo"),
        ("sp", "2026-09-01", "2026-10-02", "intervalo inclusivo"),
    ],
)
def test_planejamento_rejeita_local_ou_intervalo_invalidos(local, inicio, fim, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        janela.planejar(local, inicio, fim)


@pytest.mark.parametrize(
    ("campo", "valor", "mensagem"),
    [
        ("hourly_units", {"precipitation": "inch"}, "milímetros e horários UTC"),
        ("utc_offset_seconds", -10800, "milímetros e horários UTC"),
        ("latitude", 91, "coordenada de grade inválida"),
        ("longitude", True, "coordenada de grade inválida"),
    ],
)
def test_resposta_rejeita_unidade_fuso_ou_grade_invalidos(pedido, campo, valor, mensagem):
    resposta = resposta_horaria(pedido)
    resposta[campo] = valor

    with pytest.raises(ValueError, match=mensagem):
        janela.conferir_resposta(json.dumps(resposta), pedido)


def test_resposta_rejeita_horarios_duplicados_mesmo_com_contagem_correta(pedido):
    resposta = resposta_horaria(pedido)
    horarios = resposta["hourly"]["time"]
    horarios[-1] = horarios[-2]

    with pytest.raises(ValueError, match="cobertura pedida"):
        janela.conferir_resposta(json.dumps(resposta), pedido)


def test_baixar_repete_erros_transitorios_com_espera_crescente(pedido, monkeypatch):
    erro_transitorio = HTTPError(None, 503, "serviço indisponível", None, None)
    abrir = Mock(side_effect=[erro_transitorio, TimeoutError(), BytesIO(b'{"ok":true}')])
    espera = Mock()
    monkeypatch.setattr(janela, "urlopen", abrir)
    monkeypatch.setattr(janela.time, "sleep", espera)

    assert janela.baixar(pedido) == '{"ok":true}'
    assert abrir.call_count == 3
    assert espera.call_args_list == [call(1), call(2)]
    url = urlsplit(abrir.call_args.args[0])
    assert url.hostname == "single-runs-api.open-meteo.com"
    assert parse_qs(url.query)["run"] == [pedido.rodada]


def test_baixar_nao_repete_erro_de_requisicao(pedido, monkeypatch):
    abrir = Mock(side_effect=HTTPError(None, 400, "requisição inválida", None, None))
    monkeypatch.setattr(janela, "urlopen", abrir)

    with pytest.raises(HTTPError) as erro:
        janela.baixar(pedido)

    assert erro.value.code == 400
    abrir.assert_called_once()


def test_snapshot_reutiliza_arquivos_e_preserva_a_versao(tmp_path, baixar_simulado):
    argumentos = ("sp", "2026-09-14", "2026-09-14", "captura_teste", tmp_path)
    inicial = janela.extrair(*argumentos, "api")
    arquivos = {caminho: caminho.read_bytes() for caminho in tmp_path.rglob("*.json")}

    assert inicial == {
        "previsao": {"novos": 2, "reutilizados": 0, "horas": 144},
        "referencia": {"novos": 1, "reutilizados": 0, "horas": 24},
    }
    assert len(arquivos) == 3
    for dados in arquivos.values():
        registro = json.loads(dados)
        assert registro["coletado_em"].endswith("+00:00")
        assert registro["sha256"] == janela.sha256(registro["resposta"])
        assert json.loads(registro["resposta"])["hourly"]["precipitation"][:2] == [None, 0.0]

    assert janela.extrair(*argumentos, "snapshot") == {
        "previsao": {"novos": 0, "reutilizados": 2, "horas": 144},
        "referencia": {"novos": 0, "reutilizados": 1, "horas": 24},
    }
    assert baixar_simulado.call_count == 3
    assert {caminho: caminho.read_bytes() for caminho in tmp_path.rglob("*.json")} == arquivos


def test_snapshot_rejeita_arquivo_com_checksum_incorreto(pedido, tmp_path, baixar_simulado):
    janela.capturar(pedido, tmp_path, "captura_teste", "api")
    caminho = janela.caminho_captura(tmp_path, pedido, "captura_teste")
    registro = json.loads(caminho.read_text(encoding="utf-8"))
    registro["resposta"] += " "
    caminho.write_text(json.dumps(registro), encoding="utf-8")

    with pytest.raises(ValueError, match="Captura incompatível"):
        janela.capturar(pedido, tmp_path, "captura_teste", "snapshot")

    baixar_simulado.assert_called_once()


def test_snapshot_ausente_falha_sem_consultar_a_api(pedido, tmp_path, baixar_simulado):
    with pytest.raises(FileNotFoundError, match="Captura ausente"):
        janela.capturar(pedido, tmp_path, "captura_teste", "snapshot")

    baixar_simulado.assert_not_called()


def test_captura_incompleta_nao_grava_arquivo(pedido, tmp_path, monkeypatch):
    resposta = resposta_horaria(pedido)
    resposta["hourly"]["precipitation"].pop()
    monkeypatch.setattr(janela, "baixar", lambda _: json.dumps(resposta))

    with pytest.raises(ValueError, match="cobertura pedida"):
        janela.capturar(pedido, tmp_path, "captura_teste", "api")

    assert not list(tmp_path.rglob("*"))
