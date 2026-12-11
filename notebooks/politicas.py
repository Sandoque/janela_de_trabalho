"""Compara decisões de reagendamento sobre os mesmos turnos observados."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

REFERENCIAS = {"ERA5": "era5_mm", "INMET A701": "inmet_mm"}
PREVISOES = {"D-1": "gfs_d1_mm", "D-2": "gfs_d2_mm"}
RAZOES_PADRAO = (1, 2, 3, 4)


def comparar_politicas(turnos, limiar_mm, razoes=RAZOES_PADRAO):
    """Calcula perdas relativas. Uma unidade equivale a um reagendamento desnecessário."""
    limiar = Decimal(str(limiar_mm))
    if not limiar.is_finite() or limiar <= 0:
        raise ValueError("O limiar precisa ser positivo e finito.")
    razoes = tuple(Decimal(str(razao)) for razao in razoes)
    if not razoes or any(not razao.is_finite() or razao <= 0 for razao in razoes):
        raise ValueError("Informe pelo menos uma razão de custo positiva e finita.")
    if len(razoes) != len(set(razoes)):
        raise ValueError("As razões de custo precisam ser distintas.")

    campos = (*REFERENCIAS.values(), *PREVISOES.values())
    completos = []
    for turno in turnos:
        if any(turno[campo] is None or turno[campo] == "" for campo in campos):
            continue
        valores = {campo: Decimal(str(turno[campo])) for campo in campos}
        if any(not valor.is_finite() or valor < 0 for valor in valores.values()):
            raise ValueError("Um turno completo precisa conter precipitações finitas e não negativas.")
        completos.append({campo: valor >= limiar for campo, valor in valores.items()})
    if not completos:
        raise ValueError("É preciso ter ao menos um turno completo em todas as fontes.")

    cenarios = []
    for referencia, campo_referencia in REFERENCIAS.items():
        ocorrencias = sum(turno[campo_referencia] for turno in completos)
        erros = {
            "Sempre manter": (0, ocorrencias),
            "Sempre reagendar": (len(completos) - ocorrencias, 0),
        }
        for politica, campo_previsao in PREVISOES.items():
            falsos_positivos = sum(turno[campo_previsao] and not turno[campo_referencia] for turno in completos)
            falsos_negativos = sum(not turno[campo_previsao] and turno[campo_referencia] for turno in completos)
            erros[politica] = (falsos_positivos, falsos_negativos)

        for razao in razoes:
            perdas = {politica: fp + razao * fn for politica, (fp, fn) in erros.items()}
            menor_perda = min(perdas.values())
            for politica, (fp, fn) in erros.items():
                cenarios.append({
                    "referencia": referencia,
                    "razao_custos": razao,
                    "politica": politica,
                    "turnos": len(completos),
                    "falsos_positivos": fp,
                    "falsos_negativos": fn,
                    "perda_relativa": perdas[politica],
                    "menor_perda": perdas[politica] == menor_perda,
                })
    return cenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("turnos", type=Path, help="CSV com as quatro séries, uma linha por turno.")
    parser.add_argument("--limiar-mm", default="2.000")
    parser.add_argument("--razao", action="append", help="Custo de perder o turno / custo de reagendar em vão.")
    args = parser.parse_args()

    try:
        with args.turnos.open(encoding="utf-8", newline="") as arquivo:
            linhas = comparar_politicas(csv.DictReader(arquivo), args.limiar_mm, args.razao or RAZOES_PADRAO)
    except (OSError, KeyError, ValueError, InvalidOperation) as erro:
        parser.error(str(erro))

    print("Referência | Razão de custos | Política | Turnos | FP | FN | Perda | Menor perda")
    for linha in linhas:
        print(
            f"{linha['referencia']} | {linha['razao_custos']} | {linha['politica']} | {linha['turnos']} | "
            f"{linha['falsos_positivos']} | {linha['falsos_negativos']} | {linha['perda_relativa']:f} | "
            f"{'sim' if linha['menor_perda'] else ''}"
        )


if __name__ == "__main__":
    main()
