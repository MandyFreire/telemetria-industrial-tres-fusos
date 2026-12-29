"""Manda para o AWS IoT Core um resumo por minuto de cada site, lido do PostgreSQL.

    PG_DSN="..." MQTT_HOST=xxxx-ats.iot.us-east-2.amazonaws.com MQTT_CERT=... MQTT_CHAVE=... MQTT_CA=... python -m telemetria.nuvem

A hora sai resolvida daqui: o banco já está em UTC, e a nuvem não precisa saber de fuso nem de horário de verão.
O banco também é a fila. Sem internet nada se perde: o último minuto confirmado de cada site fica gravado, e na volta
o envio continua dele. Mandar o mesmo minuto duas vezes não duplica, porque a chave na nuvem é (site, minuto).

Sem MQTT_CERT a conexão é aberta e sem criptografia, só para testar com um broker local.
"""
import json, os, ssl, time
from datetime import datetime, timedelta, timezone

REGRA = "tres_fusos_minuto"                      # o mesmo nome da regra em nuvem/modelo.yaml
# Basic Ingest: o tópico vai direto para a regra, sem passar pelo broker, e a mensagem não é cobrada
PREFIXO = f"$aws/rules/{REGRA}/"
RECUO_INICIAL = timedelta(minutes=10)            # na primeira vez, só os últimos minutos, não o histórico
PAUSA_S = 0.2                                    # no máximo 5 por segundo ao esvaziar a fila; a tabela aceita 25

TABELA = """CREATE TABLE IF NOT EXISTS nuvem_enviado (site text PRIMARY KEY, minuto timestamptz NOT NULL)"""
# Um minuto só fecha quando chega amostra do minuto seguinte do mesmo site. O dado de cada site chega em ordem,
# então a fila da Irlanda e o arquivo atrasado do México ainda entram no minuto certo.
RESUMO = """
SELECT date_trunc('minute', ts, 'UTC') AS minuto,
       round((avg(valor) FILTER (WHERE sinal = 'velocidade'))::numeric, 3)::float8,
       (max(valor) FILTER (WHERE sinal = 'caixas_total'))::bigint,
       (array_agg(valor ORDER BY ts DESC) FILTER (WHERE sinal = 'estado'))[1]::int,
       round((avg((valor <> 1)::int) FILTER (WHERE sinal = 'estado')) * 60)::int,
       CASE WHEN bool_or(qualidade = 'BAD') THEN 'BAD' WHEN bool_or(qualidade = 'UNCERTAIN') THEN 'UNCERTAIN' ELSE 'GOOD' END,
       count(DISTINCT ts)::int
FROM telemetria
WHERE site = %(site)s AND sinal IN ('velocidade', 'caixas_total', 'estado') AND ts >= %(de)s AND ts < %(ate)s
GROUP BY 1 ORDER BY 1"""
CAMPOS = ("velocidade_ms", "caixas_total", "estado", "parado_s", "qualidade", "amostras")


def topico(site):
    return f"tres-fusos/{site}/minuto"


def pendentes(con, agora):
    """[(site, minuto, mensagem)] dos minutos fechados e ainda não confirmados pela nuvem."""
    con.execute(TABELA)
    feitos = dict(con.execute("SELECT site, minuto FROM nuvem_enviado").fetchall())
    saida = []
    # ts <= agora deixa de fora o cenário gravado de 2027
    for site, ultimo in con.execute("SELECT site, max(ts) FROM telemetria WHERE ts <= %s GROUP BY site ORDER BY site", (agora,)).fetchall():
        aberto = ultimo.astimezone(timezone.utc).replace(second=0, microsecond=0)
        de = feitos[site] + timedelta(minutes=1) if site in feitos else (agora - RECUO_INICIAL).replace(second=0, microsecond=0)
        for minuto, *valores in con.execute(RESUMO, {"site": site, "de": de, "ate": aberto}).fetchall():
            corpo = {"ts_utc": minuto.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            corpo.update((k, v) for k, v in zip(CAMPOS, valores) if v is not None)
            saida.append((site, minuto, json.dumps(corpo)))
    return sorted(saida, key=lambda x: x[1])


def enviar(con, publicar, agora=None, pausa=PAUSA_S):
    """publicar(topico, corpo) só pode voltar depois da confirmação do broker, e levanta erro se ela não vier."""
    lista = pendentes(con, agora or datetime.now(timezone.utc))
    con.commit()
    for i, (site, minuto, corpo) in enumerate(lista):
        if i:
            time.sleep(pausa)
        publicar(topico(site), corpo)
        con.execute("INSERT INTO nuvem_enviado VALUES (%s, %s) ON CONFLICT (site) DO UPDATE SET minuto = excluded.minuto", (site, minuto))
        con.commit()
    return len(lista)


def conectar():
    import paho.mqtt.client as mqtt
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=os.environ.get("MQTT_CLIENTE", "borda-tres-fusos"))
    cert = os.environ.get("MQTT_CERT")
    if cert:
        cli.tls_set(ca_certs=os.environ["MQTT_CA"], certfile=cert, keyfile=os.environ["MQTT_CHAVE"], tls_version=ssl.PROTOCOL_TLS_CLIENT)
    cli.connect(os.environ["MQTT_HOST"], int(os.environ.get("MQTT_PORTA_NUVEM", 8883 if cert else 1883)), keepalive=60)
    cli.loop_start()                             # reconecta sozinho
    prefixo = os.environ.get("MQTT_PREFIXO", PREFIXO)

    def publicar(top, corpo):
        if not cli.is_connected():
            raise ConnectionError("sem conexão com o broker")
        m = cli.publish(prefixo + top, corpo, qos=1)
        m.wait_for_publish(15)
        if not m.is_published():
            raise ConnectionError("o broker não confirmou em 15 s")
    return cli, publicar


def main():
    import psycopg
    cli, publicar = conectar()
    time.sleep(2)
    with psycopg.connect(os.environ["PG_DSN"]) as con:
        while True:
            try:
                n = enviar(con, publicar)
                if n:
                    print(f"{datetime.now(timezone.utc):%H:%M:%S} UTC, {n} enviadas", flush=True)
            except (ConnectionError, ValueError, RuntimeError) as e:
                con.rollback()
                print(f"{datetime.now(timezone.utc):%H:%M:%S} UTC, fica na fila: {e}", flush=True)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
