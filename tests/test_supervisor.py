"""Consultas do painel do supervisor num PostgreSQL de verdade. Precisa de PG_DSN com carregar_operacao.py já rodado."""
import os, sys
from datetime import timedelta
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "grafana"))
import supervisor_consultas as q
from telemetria.operacao import gerar, META_H
from telemetria.model import utc

DSN = os.environ.get("PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="sem PG_DSN")


def rodar(sql, site, agora):
    import psycopg
    sql = sql.replace("$__timeTo()", f"'{agora:%Y-%m-%dT%H:%M:%SZ}'")    # texto sem tipo, como o Grafana faz
    sql = sql.replace("$site", site)
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute(sql)
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def test_noite_da_irlanda_tem_9_horas_e_meta_de_9_horas():
    r = rodar(q.TURNO_ATUAL, "irlanda", utc(2027, 10, 31, 5, 0))[0]
    assert r["Turno (hora local)"].startswith("Noite, 30/10 22:00 até 31/10 06:00")
    assert float(r["Duração real (h)"]) == 9.0
    assert int(r["Meta do turno"]) == META_H["irlanda"] * 9


def test_caixas_do_turno_batem_com_a_verdade():
    sem, agora = gerar(), utc(2027, 10, 31, 5, 0)
    ini = utc(2027, 10, 30, 22, 0) - timedelta(hours=1)          # 22:00 de Dublin no horário de verão = 21:00 UTC
    verdade = sum(m.lidas + m.no_read for m in sem.minutos if m.site == "irlanda" and ini <= m.ts < agora)
    assert rodar(q.TURNO_ATUAL, "irlanda", agora)[0]["Caixas no turno"] == verdade


def test_parada_do_wms_aparece_com_a_causa_e_os_10_minutos():
    causas = {r["Causa"]: float(r["Minutos perdidos"]) for r in rodar(q.PARADAS_POR_CAUSA, "irlanda", utc(2027, 10, 31, 5, 0))}
    assert causas["WMS fora"] == 10.0


def test_alarme_de_sorter_parado_so_depois_de_2_minutos():
    assert not rodar(q.ALARMES, "sao-paulo", utc(2027, 10, 31, 1, 31))
    al = rodar(q.ALARMES, "sao-paulo", utc(2027, 10, 31, 1, 35))
    assert al[0]["Alarme"] == "Sorter parado" and al[0]["Detalhe"].startswith("WMS fora há 5")


def test_alarme_de_no_read_no_mexico_com_o_leitor_sujo():
    antes = rodar(q.ALARMES, "mexico", utc(2027, 10, 29, 12, 0))
    depois = rodar(q.ALARMES, "mexico", utc(2027, 10, 31, 12, 0))
    assert not any(a["Alarme"].startswith("No-read") for a in antes)
    assert any(a["Alarme"].startswith("No-read") for a in depois)


def test_alarme_de_dado_atrasado():
    al = rodar(q.ALARMES, "irlanda", utc(2027, 11, 1, 6, 10))     # depois do fim dos dados
    assert any(a["Alarme"] == "Dado atrasado" for a in al)


def test_historico_mostra_a_noite_de_9_horas_e_turnos_normais_de_8():
    h = rodar(q.HISTORICO_TURNOS, "irlanda", utc(2027, 11, 1, 6, 0))
    horas = {(r["Dia"], r["Turno"]): float(r["Horas"]) for r in h}
    assert horas[("30/10", "Noite")] == 9.0 and horas[("29/10", "Noite")] == 8.0
    # 7 dias de dados a partir de 25/10 06:00 UTC. A manhã de 25/10 em Dublin começou às 05:00 UTC, antes dos dados,
    # então ela fica de fora e sobram 20 turnos completos
    assert len(h) == 20


def test_demais_consultas_rodam():
    agora = utc(2027, 10, 31, 5, 0)
    for sql in (q.CAIXAS_POR_HORA, q.QUALIDADE_DA_SEPARACAO, q.SAUDE_DO_DADO):
        assert rodar(sql, "mexico", agora)
    assert rodar(q.PARADAS_LISTA, "irlanda", agora)[0]["Causa"] in {"WMS fora", "Rampa cheia", "Esteira travada", "Falha do leitor"}
