"""Carrega a semana de operação normalizada no PostgreSQL do painel do supervisor.

    python carregar_operacao.py "<DSN>"
"""
import sys
from pathlib import Path
import psycopg
from telemetria.semana import normalizar

AQUI = Path(__file__).parent


def carregar(dsn):
    _, contagens, paradas = normalizar()
    with psycopg.connect(dsn) as con, con.cursor() as cur:
        cur.execute((AQUI / "sql" / "operacao.sql").read_text())
        cur.execute("CREATE TEMP TABLE c_tmp (LIKE contagem)")
        with cur.copy("COPY c_tmp (site, ts, lidas, no_read, desvio_falho, rampa_cheia, rodando_s, qualidade, origem) FROM STDIN") as cp:
            for c in contagens:
                cp.write_row((c["site"], c["ts"], c["lidas"], c["no_read"], c["desvio_falho"], c["rampa_cheia"],
                              c["rodando_s"], c["qualidade"], c["origem"]))
        cur.execute("INSERT INTO contagem SELECT * FROM c_tmp ON CONFLICT DO NOTHING")
        nc = cur.rowcount
        np_ = 0
        for p in paradas:
            cur.execute("INSERT INTO parada VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (p["site"], p["inicio"], p["fim"], p["causa"], p["origem"]))
            np_ += cur.rowcount
        cur.execute((AQUI / "sql" / "oee.sql").read_text())
        # sem estatística o PostgreSQL erra o tamanho das tabelas e compila o plano à toa, o que dobra o tempo do OEE
        cur.execute("ANALYZE contagem, parada, site_config, turno_config, oee_config")
        con.commit()
    return nc, np_


if __name__ == "__main__":
    print(carregar(sys.argv[1]), "contagens e paradas novas")
