"""Visão geral e OEE. As consultas rodam num PostgreSQL de verdade, com PG_DSN e carregar_operacao.py já rodado."""
import json, os, sys
from pathlib import Path
import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "grafana"))
import visao_geral_consultas as q
from telemetria.model import utc
from telemetria.operacao import TAXA, gerar

DSN = os.environ.get("PG_DSN")
com_banco = pytest.mark.skipif(not DSN, reason="sem PG_DSN")
INCIDENTE = utc(2027, 10, 31, 1, 35)


def rodar(sql, agora):
    import psycopg
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute(sql.replace("$__timeTo()", f"'{agora:%Y-%m-%dT%H:%M:%SZ}'"))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


@com_banco
def test_oee_bate_com_a_conta_feita_direto_no_simulador():
    """Tarde do México, 30/10 das 20:00 UTC até o incidente. A referência não passa pelo banco nem pelos gateways."""
    ini, sem = utc(2027, 10, 30, 20, 0), gerar()
    m = [x for x in sem.minutos if x.site == "mexico" and ini <= x.ts < INCIDENTE]
    rodando, total = sum(x.rodando_s for x in m), sum(x.lidas + x.no_read for x in m)
    boas = sum(x.lidas - x.desvio_falho for x in m)
    esperado = 100 * (rodando / (60 * len(m))) * min(1, total / (rodando * TAXA["mexico"])) * (boas / total)
    r = {x["site"]: x for x in rodar(q.OEE_TURNO, INCIDENTE)}
    assert float(r["mexico"]["OEE %"]) == pytest.approx(esperado, abs=0.06)
    assert set(r) == set(q.SITES)


@com_banco
def test_parada_planejada_nao_derruba_a_disponibilidade_nem_vira_alarme():
    agora = utc(2027, 10, 27, 10, 30)               # meio da manutenção das 10:00 às 11:00 UTC
    assert {rodar(q.ESTADO.format(site=s), agora)[0]["Estado"] for s in q.SITES} == {"PLANEJADA"}
    assert all(float(r["Disponibilidade %"]) > 95 for r in rodar(q.OEE_TURNO, agora))
    assert rodar(q.ALARMES, agora) == []


@com_banco
def test_incidente_aparece_nos_tres_sites_ao_mesmo_tempo():
    for s in q.SITES:
        assert rodar(q.ESTADO.format(site=s), INCIDENTE)[0]["Estado"] == "PARADO"
        assert rodar(q.ESTADO.format(site=s), utc(2027, 11, 1, 6, 10))[0]["Estado"] == "SEM DADO"      # depois do fim dos dados
    parados = {r["Site"] for r in rodar(q.ALARMES, INCIDENTE) if r["Alarme"] == "Sorter parado"}
    assert parados == set(q.SITES.values())


@com_banco
def test_historico_so_tem_turno_completo():
    h = rodar(q.OEE_HISTORICO, utc(2027, 11, 1, 6, 0))
    assert h[0]["Dia"] == "31/10"
    assert not any(r["Dia"] == "24/10" for r in h)
    assert all(0 < float(v) <= 100 for r in h for k, v in r.items() if k in q.SITES.values() and v is not None)


def test_todos_os_paineis_tem_atalhos_para_paineis_que_existem():
    paineis = {d["uid"]: d for d in (json.loads(p.read_text()) for p in (RAIZ / "grafana/dashboards").glob("*.json"))}
    assert {"visao-geral", "supervisor-turno", "tres-fusos", "plantao"} <= set(paineis)
    for uid in ("visao-geral", "supervisor-turno", "tres-fusos", "plantao"):
        assert paineis[uid]["links"] and {l["url"].removeprefix("/d/") for l in paineis[uid]["links"]} <= set(paineis)


def test_capacidade_nominal_e_a_do_simulador():
    sql = (RAIZ / "sql/oee.sql").read_text()
    for site, taxa in TAXA.items():
        assert f"('{site}', {round(taxa * 3600)})" in sql
