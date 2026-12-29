"""Roda o cenário completo com os protocolos de verdade: Modbus TCP, MQTT, arquivos CSV e OPC UA.

O tempo é simulado (2 horas em poucos segundos), mas os bytes trafegam de fato pelos protocolos.
"""
import asyncio, json, logging, shutil
from datetime import timedelta
from pathlib import Path

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer
from amqtt.broker import Broker
from amqtt.client import MQTTClient
from amqtt.mqtt.constants import QOS_1
from asyncua import Client

from . import planta, opcua_servidor
from .central import Historiador
from .relogio import CorrecaoDeRelogio
from .sites import sao_paulo as sp, irlanda as ie, mexico as mx
from .gateways import modbus_sp, mqtt_ie, csv_mx
from .model import utc

logging.getLogger("amqtt").setLevel(logging.ERROR)
logging.getLogger("pymodbus").setLevel(logging.ERROR)
logging.getLogger("asyncua").setLevel(logging.ERROR)

LINK_IE_FORA = (utc(2027, 10, 31, 1, 20, 0), utc(2027, 10, 31, 1, 45, 0))
LOTE_MX_DUPLICADO = utc(2027, 10, 31, 1, 35, 0)
MODBUS_PORTA, MQTT_PORTA = 5021, 1884


async def rodar(pasta_ftp: Path):
    shutil.rmtree(pasta_ftp, ignore_errors=True)
    pasta_ftp.mkdir(parents=True)
    sorters = {s: planta.Sorter(s) for s in ("sao-paulo", "irlanda", "mexico")}
    hist = Historiador()
    ev = {"ingenuo": [], "verdade_ie": {}, "chegada_ie": [], "lidos_mx": set(), "erros_relogio_sp": []}

    # Modbus: o CLP de São Paulo
    bloco = ModbusSequentialDataBlock(0, [0] * (sp.TAMANHO + 1))
    ctx = ModbusServerContext(devices=ModbusDeviceContext(hr=bloco), single=True)
    srv_mb = asyncio.create_task(StartAsyncTcpServer(context=ctx, address=("127.0.0.1", MODBUS_PORTA)))
    await asyncio.sleep(0.5)
    cli_mb = AsyncModbusTcpClient("127.0.0.1", port=MODBUS_PORTA)
    await cli_mb.connect()
    correcao = CorrecaoDeRelogio(sp.TZ)

    # MQTT: broker central e dois clientes (Node-RED na Irlanda e o gateway central)
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{MQTT_PORTA}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await broker.start()
    pub, sub = MQTTClient(), MQTTClient()
    await pub.connect(f"mqtt://127.0.0.1:{MQTT_PORTA}/")
    await sub.connect(f"mqtt://127.0.0.1:{MQTT_PORTA}/")
    await sub.subscribe([(ie.TOPICO, QOS_1)])
    gw_ie, borda_ie = mqtt_ie.GatewayIrlanda(), mqtt_ie.GuardaEReenvia()

    # OPC UA central
    srv_ua, nos = await opcua_servidor.criar()
    await srv_ua.start()

    async def consumir_mqtt():
        while True:
            msg = await sub.deliver_message()
            payload = bytes(msg.publish_packet.payload.data)
            ev["chegada_ie"].append(json.loads(payload)["seq"])
            for a in gw_ie.decodificar(payload):
                if hist.gravar(a):
                    await opcua_servidor.publicar(srv_ua, nos, a)
    tarefa_mqtt = asyncio.create_task(consumir_mqtt())

    lote_mx, seq_ie = [], 0
    for t in planta.instantes():
        for s in sorters.values():
            s.passo(t)
        # São Paulo, Modbus
        ctx[0].setValues(3, 0, sp.registradores(sorters["sao-paulo"], t))
        rr = await cli_mb.read_holding_registers(0, count=sp.TAMANHO)
        for a in modbus_sp.decodificar(rr.registers, t, correcao):
            if hist.gravar(a):
                await opcua_servidor.publicar(srv_ua, nos, a)
        ev["ingenuo"].append(("sao-paulo", modbus_sp.ingenuo(rr.registers), sorters["sao-paulo"].estado))
        # Irlanda, MQTT com guarda e reenvio na borda
        seq_ie += 1
        ev["verdade_ie"][seq_ie] = t
        payload = ie.mensagem(seq_ie, sorters["irlanda"], t)
        ev["ingenuo"].append(("irlanda", json.loads(payload)["ts"], sorters["irlanda"].estado))
        link_ok = not (LINK_IE_FORA[0] <= t < LINK_IE_FORA[1])
        envios = []
        borda_ie.enviar(payload, link_ok, envios.append)
        for p in envios:
            await pub.publish(ie.TOPICO, p, qos=QOS_1)
        # México, CSV a cada 30 s, arquivo a cada 5 min
        if t.second % 30 == 0:
            lote_mx += mx.linhas(sorters["mexico"], t)
            ev["ingenuo"].append(("mexico", lote_mx[-1].split(";")[0] + " " + lote_mx[-1].split(";")[1], sorters["mexico"].estado))
        prox = t + planta.PASSO
        if prox.minute % 5 == 0 and prox.second == 0 and lote_mx:
            nome = pasta_ftp / f"mx_sorter01_{prox:%Y%m%dT%H%MZ}.csv"
            nome.write_text(mx.CABECALHO + "\n".join(lote_mx) + "\n")
            if prox == LOTE_MX_DUPLICADO:      # o script reenviou o mesmo lote com outro nome
                (pasta_ftp / (nome.stem + "_reenvio.csv")).write_text(nome.read_text())
            lote_mx = []
        for arq in sorted(pasta_ftp.glob("*.csv")):
            if arq.name not in ev["lidos_mx"]:
                ev["lidos_mx"].add(arq.name)
                for a in csv_mx.ler(arq):
                    if hist.gravar(a):
                        await opcua_servidor.publicar(srv_ua, nos, a)

    await asyncio.sleep(1.0)
    # um cliente OPC UA lê o valor final para conferir o SourceTimestamp
    async with Client("opc.tcp://127.0.0.1:4841/tres-fusos/") as c:
        lidos = {}
        for tag, no in nos.items():
            dv = await c.get_node(no.nodeid).read_data_value(raise_on_bad_status=False)
            lidos[tag] = dv.SourceTimestamp
    tarefa_mqtt.cancel()
    cli_mb.close()
    await pub.disconnect(); await sub.disconnect(); await broker.shutdown()
    await srv_ua.stop()
    srv_mb.cancel()
    return sorters, hist, ev, borda_ie, lidos
