import csv
from decimal import Decimal
from pathlib import Path

import pytest

from politicas import comparar_politicas

EVIDENCIA = Path(__file__).resolve().parents[1] / "evidencias" / "setembro-2026" / "turnos.csv"


def test_estudo_reproduz_o_ponto_de_empate_e_inclui_as_politicas_sem_previsao():
    with EVIDENCIA.open(encoding="utf-8", newline="") as arquivo:
        cenarios = comparar_politicas(csv.DictReader(arquivo), "2.000")

    assert {cenario["turnos"] for cenario in cenarios} == {29}
    melhores = {}
    for cenario in cenarios:
        if cenario["menor_perda"]:
            melhores.setdefault((cenario["referencia"], cenario["razao_custos"]), set()).add(cenario["politica"])
    assert melhores == {
        ("INMET A701", 1): {"D-2"},
        ("INMET A701", 2): {"D-1", "D-2"},
        ("INMET A701", 3): {"D-1"},
        ("INMET A701", 4): {"Sempre reagendar"},
        ("ERA5", 1): {"Sempre manter"},
        ("ERA5", 2): {"Sempre manter"},
        ("ERA5", 3): {"Sempre manter"},
        ("ERA5", 4): {"Sempre reagendar"},
    }


def test_o_limiar_inclui_o_valor_exato_e_a_razao_aceita_fracoes():
    turnos = [
        {"gfs_d1_mm": "2", "gfs_d2_mm": "0.8", "inmet_mm": "2", "era5_mm": "0"},
        {"gfs_d1_mm": "3", "gfs_d2_mm": "0", "inmet_mm": None, "era5_mm": "2"},
    ]

    cenarios = comparar_politicas(turnos, 2, ["1.5"])
    assert {cenario["turnos"] for cenario in cenarios} == {1}
    d2_inmet = next(c for c in cenarios if c["politica"] == "D-2" and c["referencia"] == "INMET A701")
    assert (d2_inmet["falsos_positivos"], d2_inmet["falsos_negativos"]) == (0, 1)
    assert d2_inmet["perda_relativa"] == Decimal("1.5")


def test_sem_cobertura_em_comum_nao_vira_perda_zero():
    incompleto = {"gfs_d1_mm": "", "gfs_d2_mm": "0", "inmet_mm": "0", "era5_mm": "0"}
    with pytest.raises(ValueError, match="turno completo"):
        comparar_politicas([incompleto], 2)
