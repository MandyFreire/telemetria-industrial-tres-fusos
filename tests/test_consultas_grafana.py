"""Roda as consultas do dashboard num PostgreSQL de verdade, com a macro do Grafana trocada pelo intervalo.

Precisa da variável PG_DSN apontando para um banco já carregado por carregar_postgres.py.
Sem PG_DSN, o teste é pulado.
"""
import os, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "grafana"))
import consultas as q

DSN = os.environ.get("PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="sem PG_DSN")
JANELA = "ts BETWEEN '2027-10-31T00:30:00Z' AND '2027-10-31T02:30:00Z'"


def rodar(sql):
    import psycopg
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute(sql.replace("$__timeFilter(ts)", JANELA))
        return cur.fetchall()


def test_estado_agora_dos_tres():
    for site in q.SITES:
        r = rodar(q.ESTADO_AGORA.format(site=site))
        assert len(r) == 1 and r[0][1] == 1      # no fim da janela os três voltaram a rodar


def test_linha_do_tempo_tem_os_tres_e_a_parada_comeca_no_mesmo_instante():
    r = rodar(q.ESTADO_LINHA_DO_TEMPO)
    assert {m for _, m, _ in r} == set(q.SITES.values())
    primeiras = {}
    for t, m, v in r:
        if v == 0 and m not in primeiras:
            primeiras[m] = t
    assert len(set(primeiras.values())) == 1


def test_minutos_parado_perto_de_10():
    for site, minutos, _ in rodar(q.MINUTOS_PARADO):
        assert 9.5 <= float(minutos) <= 10.5, (site, minutos)


def test_velocidade_e_caixas_e_qualidade():
    assert max(v for _, _, v in rodar(q.VELOCIDADE)) <= 2.2 + 1e-6
    assert all(n > 0 for _, n in rodar(q.CAIXAS))
    quals = {(s, ql) for s, ql, _, _ in rodar(q.QUALIDADE)}
    assert ("México", "UNCERTAIN") in quals and ("São Paulo", "GOOD") in quals
