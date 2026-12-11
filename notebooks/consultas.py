"""Chave e junção horária compartilhadas pela simulação e pelos testes."""

from janela import MODELOS

CHAVE_HORARIA = ("captura_id", "fonte", "local_id", "modelo", "rodada_utc", "hora_valida_utc")


def condicao_merge_horario():
    return "\n        AND ".join(
        f"atual.{coluna} {'<=>' if coluna == 'rodada_utc' else '='} nova.{coluna}"
        for coluna in CHAVE_HORARIA
    )


def consulta_horas(silver, local_id, captura_id):
    return f"""
    SELECT j.*, prev.precipitacao_mm AS prevista_mm, ref.precipitacao_mm AS referencia_mm
    FROM janelas_planejadas j
    LEFT JOIN {silver} prev
        ON prev.captura_id = '{captura_id}' AND prev.fonte = 'previsao' AND prev.local_id = '{local_id}'
        AND prev.modelo = '{MODELOS["previsao"]}' AND prev.rodada_utc = j.rodada_utc
        AND prev.hora_valida_utc = j.hora_valida_utc AND prev.qualidade = 'OK'
    LEFT JOIN {silver} ref
        ON ref.captura_id = '{captura_id}' AND ref.fonte = 'referencia' AND ref.local_id = '{local_id}'
        AND ref.modelo = '{MODELOS["referencia"]}' AND ref.rodada_utc IS NULL
        AND ref.hora_valida_utc = j.hora_valida_utc AND ref.qualidade = 'OK'
    """
