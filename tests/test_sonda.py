"""Sonda de saúde lendo um PostgreSQL de verdade. Precisa de PG_DSN."""
import json, os, threading, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

DSN = os.environ.get("PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="sem PG_DSN")


def test_sonda_mede_atraso_link_fila_e_ftp(tmp_path: Path):
    import psycopg
    from telemetria.sonda import medir
    agora = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    with psycopg.connect(DSN) as c:
        c.execute((Path(__file__).parent.parent / "sql" / "schema.sql").read_text())
        c.execute("DELETE FROM telemetria WHERE ts BETWEEN %s AND %s", (agora - timedelta(hours=1), agora + timedelta(hours=1)))
        for site, atraso in (("sao-paulo", 10), ("irlanda", 400), ("mexico", 30)):
            c.execute("INSERT INTO telemetria VALUES (%s,%s,'velocidade',%s,2.0,'m/s','GOOD','teste')",
                      (f"{site}/sorter01/velocidade", site, agora - timedelta(seconds=atraso)))
        c.execute("INSERT INTO telemetria VALUES ('irlanda/sorter01/velocidade','irlanda','velocidade',%s,1.8,'m/s','GOOD','futuro')",
                  (agora + timedelta(minutes=30),))           # dado com hora no futuro não pode virar atraso negativo
        c.commit()
    estado = tmp_path / "estado.json"
    estado.write_text(json.dumps({"atualizado_utc": agora.isoformat(), "irlanda": {"link_ok": 0, "fila": 37}}))
    ftp = tmp_path / "ftp"; ftp.mkdir(); (ftp / "a.csv").write_text("x"); os.utime(ftp / "a.csv", (time.time() - 700, time.time() - 700))
    m = medir(DSN, estado, ftp, agora)
    assert m["sites"]["irlanda"]["atraso_s"] == 400 and m["sites"]["sao-paulo"]["atraso_s"] == 10
    assert m["irlanda"]["link_ok"] == 0 and m["irlanda"]["fila"] == 37
    assert 690 < m["mexico"]["ftp_idade_s"] < 720
    assert m["sao_paulo"]["velocidade_gateway"] == 2.0
    with psycopg.connect(DSN) as c:
        c.execute("DELETE FROM telemetria WHERE origem IN ('teste', 'futuro')"); c.commit()


def test_regra_de_congelado():
    from telemetria.sonda import congelado
    anda, morto, rodando = list(range(20)), [500] * 20, [1] * 20
    assert congelado(morto, rodando, 570, 600)
    assert not congelado(anda, rodando, 570, 600)                 # operação normal
    assert not congelado([500] * 19 + [501], rodando, 570, 600)   # andou pouco, mas andou
    assert not congelado(morto, [0] * 20, 570, 600)               # sorter parado, contador parado é o certo
    assert not congelado(morto, [0] + [1] * 19, 570, 600)         # parou em parte da janela, ainda não dá para afirmar
    assert not congelado(morto, rodando, 300, 600)                # janela pela metade
    assert not congelado(morto[:9], rodando[:9], 570, 600)        # poucas amostras
    assert not congelado([], [], 0, 600)


def test_sonda_acha_site_congelado_com_hora_nova():
    """Velocidade e estado iguais nos três. Só São Paulo está congelado: Irlanda conta caixas e México está parado."""
    import psycopg
    from telemetria.sonda import medir
    agora = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    with psycopg.connect(DSN) as c:
        c.execute((Path(__file__).parent.parent / "sql" / "schema.sql").read_text())
        c.execute("DELETE FROM telemetria WHERE ts BETWEEN %s AND %s", (agora - timedelta(hours=1), agora + timedelta(hours=1)))
        for k in range(25):                                   # uma amostra por 30 s, todas recentes
            ts = agora - timedelta(seconds=30 * k)
            for site, vel, caixas, estado in (("sao-paulo", 2.0, 900, 1), ("irlanda", 1.8, 900 - k, 1), ("mexico", 0.0, 900, 0)):
                for sinal, valor in (("velocidade", vel), ("caixas_total", caixas), ("estado", estado)):
                    c.execute("INSERT INTO telemetria VALUES (%s,%s,%s,%s,%s,'','GOOD','teste')", (f"{site}/sorter01/{sinal}", site, sinal, ts, valor))
        c.commit()
    m = medir(DSN, Path("nao-existe.json"), Path("."), agora)
    with psycopg.connect(DSN) as c:
        c.execute("DELETE FROM telemetria WHERE origem = 'teste'"); c.commit()
    assert m["sites"]["sao-paulo"]["atraso_s"] == 0           # o atraso diz que está tudo em dia
    assert {s: m["sites"][s]["congelado"] for s in ("sao-paulo", "irlanda", "mexico")} == {"sao-paulo": 1, "irlanda": 0, "mexico": 0}
