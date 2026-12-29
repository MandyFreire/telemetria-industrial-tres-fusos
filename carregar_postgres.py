"""Carrega results/normalizado.csv no PostgreSQL que o Grafana lê.

    python carregar_postgres.py "postgresql://grafana:grafana@localhost:5432/telemetria"
"""
import csv, sys
from pathlib import Path
import psycopg

AQUI = Path(__file__).parent


def carregar(dsn):
    with psycopg.connect(dsn) as con, con.cursor() as cur:
        cur.execute((AQUI / "sql" / "schema.sql").read_text())
        n = 0
        with open(AQUI / "results" / "normalizado.csv") as f:
            for r in csv.DictReader(f):
                site, _, sinal = r["tag"].split("/")
                cur.execute("""INSERT INTO telemetria VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (tag, ts) DO NOTHING""",
                            (r["tag"], site, sinal, r["ts_utc"], float(r["valor"]), r["unidade"], r["qualidade"], r["origem_do_tempo"]))
                n += cur.rowcount
        con.commit()
    return n


if __name__ == "__main__":
    print(carregar(sys.argv[1]), "linhas novas")
