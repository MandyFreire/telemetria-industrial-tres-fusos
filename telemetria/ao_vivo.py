"""Modo ao vivo: os três sites rodando em tempo real, com caos programado, para o Zabbix e o Grafana vigiarem.

    PG_DSN="..." python -m telemetria.ao_vivo

Variáveis: MODBUS_PORTA (5020), MQTT_PORTA (1883), PASTA_FTP (results/ftp_ao_vivo), ESTADO (results/estado_borda.json),
PASSO em segundos (5), DURACAO em segundos (0 = para sempre).
Caos programado a cada hora: São Paulo para dos minutos 10 a 12, Irlanda de 25 a 27, México de 40 a 42.
O link da Irlanda cai dos minutos 50 a 53 e a borda guarda as mensagens.
Nas horas pares, o script do México para de entregar arquivos dos minutos 0 a 11 e depois entrega tudo de uma vez.
O CLP de São Paulo obedece a quem escreve no registrador de estado, como um CLP sem proteção. Ver seguranca/intruso.py.
"""
import asyncio, json, logging, os, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import psycopg
from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer
from pymodbus.client import AsyncModbusTcpClient
from amqtt.broker import Broker
from amqtt.client import MQTTClient
from amqtt.mqtt.constants import QOS_1

from .planta import NOMINAL, CAIXAS_POR_SEGUNDO, Sorter
from .relogio import CorrecaoDeRelogio
from .sites import sao_paulo as sp, irlanda as ie, mexico as mx
from .gateways import modbus_sp, mqtt_ie, csv_mx

for n in ("amqtt", "pymodbus", "transitions"):
    logging.getLogger(n).setLevel(logging.ERROR)

PARADAS = {"sao-paulo": (10, 12), "irlanda": (25, 27), "mexico": (40, 42)}
LINK_IE_FORA = (50, 53)
MX_SCRIPT_PARADO = (0, 12)          # nas horas pares, o script do México não entrega arquivo do minuto 0 ao 11
SQL = """INSERT INTO telemetria VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tag, ts) DO NOTHING"""


def parado(site, t):
    a, b = PARADAS[site]
    return a <= t.minute < b


def atualizar(s, t, passo, parada_externa=False):
    """parada_externa: alguém zerou o estado pela rede. O sorter para, mas o programa do CLP não carimba a hora."""
    novo = 0 if parado(s.site, t) or parada_externa else 1
    if s.estado and not novo and not parada_externa:
        s.ultima_parada = t
    s.estado = novo
    alvo = NOMINAL[s.site] * s.estado
    dv = 0.4 * passo
    s.velocidade = min(alvo, s.velocidade + dv) if alvo > s.velocidade else max(alvo, s.velocidade - dv)
    if s.estado:
        s.caixas += CAIXAS_POR_SEGUNDO[s.site] * passo * s.velocidade / NOMINAL[s.site]


def carimbo_novo(amostra, ultimo):
    """O CLP repete o último carimbo a cada leitura. Só vale gravar quando ele muda mais que a folga da correção do relógio."""
    return ultimo is None or abs((amostra.ts_utc - ultimo).total_seconds()) > 2


def gravar(con, amostras):
    with con.cursor() as cur:
        for a in amostras:
            cur.execute(SQL, (a.tag, a.site, a.sinal, a.ts_utc, float(a.valor), a.unidade, a.qualidade, a.origem))
    con.commit()


async def main():
    dsn = os.environ["PG_DSN"]
    porta_mb = int(os.environ.get("MODBUS_PORTA", 5020))
    porta_mq = int(os.environ.get("MQTT_PORTA", 1883))
    pasta = Path(os.environ.get("PASTA_FTP", "results/ftp_ao_vivo")); pasta.mkdir(parents=True, exist_ok=True)
    estado_arq = Path(os.environ.get("ESTADO", "results/estado_borda.json"))
    passo = float(os.environ.get("PASSO", 5))
    duracao = float(os.environ.get("DURACAO", 0))
    con = psycopg.connect(dsn)
    from pathlib import Path as P
    con.execute((P(__file__).parent.parent / "sql" / "schema.sql").read_text()); con.commit()

    ctx = ModbusServerContext(devices=ModbusDeviceContext(hr=ModbusSequentialDataBlock(0, [0] * (sp.TAMANHO + 1))), single=True)
    asyncio.create_task(StartAsyncTcpServer(context=ctx, address=("0.0.0.0", porta_mb)))
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"0.0.0.0:{porta_mq}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await broker.start()
    await asyncio.sleep(0.5)
    cli = AsyncModbusTcpClient("127.0.0.1", port=porta_mb); await cli.connect()
    # keep_alive 0: com o link fora ninguém publica, e o padrão de 10 s derruba a conexão por silêncio. O cliente volta sozinho,
    # mas sem a assinatura do tópico, e a Irlanda parava de gravar até reiniciar
    pub, sub = (MQTTClient(config={"keep_alive": 0}) for _ in range(2))
    await pub.connect(f"mqtt://127.0.0.1:{porta_mq}/"); await sub.connect(f"mqtt://127.0.0.1:{porta_mq}/")
    await sub.subscribe([(ie.TOPICO, QOS_1)])
    gw_ie, borda, corr = mqtt_ie.GatewayIrlanda(), mqtt_ie.GuardaEReenvia(), CorrecaoDeRelogio(sp.TZ)

    async def consumir():
        while True:
            m = await sub.deliver_message()
            if m is None:                                      # cliente desconectado no encerramento
                return
            gravar(con, gw_ie.decodificar(bytes(m.publish_packet.payload.data)))
    asyncio.create_task(consumir())

    sorters = {s: Sorter(s, velocidade=NOMINAL[s]) for s in NOMINAL}
    lidos, lote, seq, inicio = set(), [], 0, time.monotonic()
    escrito, externa, carimbo = None, False, None
    while not duracao or time.monotonic() - inicio < duracao:
        t = datetime.now(timezone.utc).replace(microsecond=0)
        no_clp = ctx[0].getValues(3, sp.REG_ESTADO, 1)[0]
        if escrito is not None and no_clp != escrito:          # o estado mudou sem ser o programa do CLP
            externa = no_clp == 0
        for s in sorters.values():
            atualizar(s, t, passo, externa and s.site == "sao-paulo")
        escrito = sorters["sao-paulo"].estado
        ctx[0].setValues(3, 0, sp.registradores(sorters["sao-paulo"], t))
        rr = await cli.read_holding_registers(0, count=sp.TAMANHO)
        amostras = [a for a in modbus_sp.decodificar(rr.registers, t, corr) if a.sinal != "ultima_parada" or carimbo_novo(a, carimbo)]
        carimbo = next((a.ts_utc for a in amostras if a.sinal == "ultima_parada"), carimbo)
        gravar(con, amostras)                                  # estado e carimbo na mesma transação
        seq += 1
        link_ok = not (LINK_IE_FORA[0] <= t.minute < LINK_IE_FORA[1])
        envios = []
        borda.enviar(ie.mensagem(seq, sorters["irlanda"], t), link_ok, envios.append)
        for p in envios:
            await pub.publish(ie.TOPICO, p, qos=QOS_1)
        lote += mx.linhas(sorters["mexico"], t)
        mx_parado = t.hour % 2 == 0 and MX_SCRIPT_PARADO[0] <= t.minute < MX_SCRIPT_PARADO[1]
        if t.second < passo and lote and not mx_parado:        # um arquivo por minuto, com o atraso acumulado quando volta
            (pasta / f"mx_sorter01_{t:%Y%m%dT%H%M%SZ}.csv").write_text(mx.CABECALHO + "\n".join(lote) + "\n"); lote = []
        for arq in sorted(pasta.glob("*.csv")):
            if arq.name not in lidos:
                lidos.add(arq.name); gravar(con, csv_mx.ler(arq))
        estado_arq.write_text(json.dumps({"atualizado_utc": t.isoformat(), "irlanda": {"link_ok": int(link_ok), "fila": len(borda.fila)}}))
        await asyncio.sleep(max(0, passo - (datetime.now(timezone.utc) - t).total_seconds()))
    cli.close()
    await pub.disconnect(); await sub.disconnect()
    await broker.shutdown()
    con.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
