import sqlite3
from contextlib import closing

from consultas import condicao_merge_horario, consulta_horas


def test_gold_reproduz_captura_original_sem_misturar_as_duas_fontes():
    with closing(sqlite3.connect(":memory:")) as banco:
        banco.executescript("""
            CREATE TABLE janelas_planejadas (rodada_utc TEXT, hora_valida_utc TEXT);
            INSERT INTO janelas_planejadas VALUES ('2026-09-10 00:00', '2026-09-11 12:00');
            CREATE TABLE silver (
                captura_id TEXT, fonte TEXT, local_id TEXT, modelo TEXT, rodada_utc TEXT,
                hora_valida_utc TEXT, qualidade TEXT, precipitacao_mm REAL
            );
            INSERT INTO silver VALUES
                ('original', 'previsao', 'sp', 'gfs_seamless', '2026-09-10 00:00', '2026-09-11 12:00', 'OK', 2.3),
                ('original', 'referencia', 'sp', 'era5', NULL, '2026-09-11 12:00', 'OK', 0),
                ('revisada', 'previsao', 'sp', 'gfs_seamless', '2026-09-10 00:00', '2026-09-11 12:00', 'OK', 0.8),
                ('revisada', 'referencia', 'sp', 'era5', NULL, '2026-09-11 12:00', 'OK', 1.2);
        """)

        original = banco.execute(consulta_horas("silver", "sp", "original")).fetchall()
        revisada = banco.execute(consulta_horas("silver", "sp", "revisada")).fetchall()

    assert [r[-2:] for r in original] == [(2.3, 0)]
    assert [r[-2:] for r in revisada] == [(0.8, 1.2)]


def test_chave_do_merge_respeita_a_captura_e_casa_rodadas_nulas():
    # IS é a igualdade que também casa NULL com NULL no SQLite.
    condicao = condicao_merge_horario().replace("<=>", "IS")
    with closing(sqlite3.connect(":memory:")) as banco:
        pares = banco.execute(f"""
            WITH horas(captura_id, fonte, local_id, modelo, rodada_utc, hora_valida_utc) AS (VALUES
                ('original', 'referencia', 'sp', 'era5', NULL, '2026-09-11 12:00'),
                ('revisada', 'referencia', 'sp', 'era5', NULL, '2026-09-11 12:00')
            )
            SELECT atual.captura_id, nova.captura_id
            FROM horas atual JOIN horas nova ON {condicao}
            ORDER BY atual.captura_id, nova.captura_id
        """).fetchall()

    assert pares == [("original", "original"), ("revisada", "revisada")]
