"""Sonda de saúde da telemetria. Um endpoint HTTP em JSON que o Zabbix lê com um item HTTP agent.

    PG_DSN="..." python -m telemetria.sonda          # escuta na porta SONDA_PORTA (8088), caminho /saude

Responde o que o supervisor não precisa ver, mas o plantão de TI e OT precisa:
atraso do último dado de cada site, link e fila de reenvio da Irlanda, idade do último arquivo do México
e a última velocidade de São Paulo que o gateway gravou, para comparar com a leitura Modbus direta do Zabbix.

Também aponta site CONGELADO, o caso que o atraso não pega. A amostra chega com hora nova,
o link está verde, mas o valor morreu. Isso acontece quando o CLP para e o gateway segue
publicando o último valor. Velocidade e estado não servem de prova, porque ficam constantes
com o sorter rodando normalmente. A prova é o contador de caixas: se o estado diz "rodando"
na janela inteira e o contador não anda, o dado está congelado. Com o sorter parado o contador
fica parado mesmo, então nada é acusado.

E aponta PARADA SEM CARIMBO em São Paulo. Quando o programa do CLP para o sorter, ele carimba a hora em ultima_parada.
Se o estado foi a zero e não há carimbo novo, quem parou não foi o programa: alguém escreveu no registrador pela rede.
"""
import json, os, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import psycopg


JANELA_CONGELADO_S = int(os.environ.get("JANELA_CONGELADO_S", 600))
MIN_AMOSTRAS_CONGELADO = int(os.environ.get("MIN_AMOSTRAS_CONGELADO", 10))


def congelado(caixas, estados, cobertura_s, janela_s=JANELA_CONGELADO_S, min_amostras=MIN_AMOSTRAS_CONGELADO):
    """True quando o estado diz rodando (1) na janela inteira e o contador de caixas não saiu do lugar.

    cobertura_s é o tempo entre a primeira e a última amostra. Abaixo de 80 % da janela (partida, buraco no dado)
    não dá para afirmar nada, e a resposta é False.
    """
    if len(caixas) < min_amostras or cobertura_s < 0.8 * janela_s:
        return False
    return bool(estados) and all(e == 1 for e in estados) and max(caixas) == min(caixas)

ESPERA_CARIMBO_S = 15        # tempo para o carimbo chegar antes de acusar
FOLGA_CARIMBO_S = 5          # erro aceito na correção do relógio do CLP
RETEM_CARIMBO_S = 600        # uma parada curta continua acusada por este tempo, senão some entre duas leituras do Zabbix


def parada_sem_carimbo(cur, site, agora):
    """1 quando a parada mais recente do site começou sem o CLP carimbar a hora. Olha a parada em curso ou a que acabou há pouco."""
    estado = "SELECT {}(ts) FROM telemetria WHERE site = %s AND sinal = 'estado' AND valor = %s AND ts > %s AND ts <= %s"
    um = lambda sql, *p: cur.execute(sql, p).fetchone()[0]
    inicio_dos_tempos = datetime(1970, 1, 1, tzinfo=timezone.utc)
    fim = um(estado.format("max"), site, 0, agora - timedelta(seconds=RETEM_CARIMBO_S), agora)
    rodava = fim and um(estado.format("max"), site, 1, inicio_dos_tempos, fim)
    if not rodava:                                             # rodando há muito tempo, ou já parado quando o histórico começa
        return 0
    parou = um(estado.format("min"), site, 0, rodava, fim)
    if (agora - parou).total_seconds() < ESPERA_CARIMBO_S:
        return 0
    folga = timedelta(seconds=FOLGA_CARIMBO_S)
    return int(not um("SELECT count(*) FROM telemetria WHERE site = %s AND sinal = 'ultima_parada' AND ts BETWEEN %s AND %s",
                      site, rodava - folga, parou + folga))


def medir(dsn, estado_arq, pasta_ftp, agora=None):
    agora = agora or datetime.now(timezone.utc)
    out = {"gerado_utc": agora.isoformat(), "sites": {}}
    with psycopg.connect(dsn) as c, c.cursor() as cur:
        cur.execute("SELECT site, max(ts) FROM telemetria WHERE ts <= %s GROUP BY site", (agora,))
        for site, ult in cur.fetchall():
            out["sites"][site] = {"ultimo_utc": ult.isoformat(), "atraso_s": round((agora - ult).total_seconds(), 1), "congelado": 0}
            # a janela termina na última amostra, e não em agora, para o México, que chega em lotes, também ter janela cheia
            cur.execute("""SELECT coalesce(array_agg(valor) FILTER (WHERE sinal = 'caixas_total'), '{}'),
                                  coalesce(array_agg(valor) FILTER (WHERE sinal = 'estado'), '{}'),
                                  coalesce(extract(epoch FROM max(ts) - min(ts)), 0)::float8
                           FROM telemetria WHERE site = %s AND sinal IN ('caixas_total', 'estado') AND ts > %s AND ts <= %s""",
                        (site, ult - timedelta(seconds=JANELA_CONGELADO_S), ult))
            out["sites"][site]["congelado"] = int(congelado(*cur.fetchone()))
        cur.execute("SELECT valor FROM telemetria WHERE tag = %s AND ts <= %s ORDER BY ts DESC LIMIT 1", ("sao-paulo/sorter01/velocidade", agora))
        r = cur.fetchone()
        out["sao_paulo"] = {"velocidade_gateway": r[0] if r else None, "parada_sem_carimbo": parada_sem_carimbo(cur, "sao-paulo", agora)}
    try:
        e = json.loads(Path(estado_arq).read_text())
        out["irlanda"] = {"link_ok": int(e["irlanda"]["link_ok"]), "fila": int(e["irlanda"]["fila"]),
                          "estado_idade_s": round((agora - datetime.fromisoformat(e["atualizado_utc"])).total_seconds(), 1)}
    except (OSError, ValueError, KeyError):
        out["irlanda"] = {"link_ok": 0, "fila": -1, "estado_idade_s": -1}
    arqs = sorted(Path(pasta_ftp).glob("*.csv"), key=lambda p: p.stat().st_mtime)
    out["mexico"] = {"ftp_idade_s": round(time.time() - arqs[-1].stat().st_mtime, 1) if arqs else -1, "arquivos": len(arqs)}
    return out


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip("/") != "/saude":
            self.send_error(404); return
        corpo = json.dumps(medir(os.environ["PG_DSN"], os.environ.get("ESTADO", "results/estado_borda.json"),
                                 os.environ.get("PASTA_FTP", "results/ftp_ao_vivo")), ensure_ascii=False).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(corpo)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("SONDA_PORTA", 8088))), Handler).serve_forever()
