"""Um intruso escreve no CLP simulado de São Paulo. O que o SCADA vê e o que o Suricata vê?

    sudo python seguranca/teste_intruso.py

Precisa de Linux, root (para capturar em lo), suricata 7 e tcpdump. Só fala com 127.0.0.1: o CLP é o simulador deste projeto.
O gateway sai de 127.0.0.1 e o intruso de 127.0.0.2. Dura uns 30 s.
"""
import asyncio, json, logging, shutil, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent), str(AQUI)]
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer

from telemetria.gateways import modbus_sp
from telemetria.planta import CAIXAS_POR_SEGUNDO, NOMINAL, Sorter
from telemetria.relogio import CorrecaoDeRelogio
from telemetria.sites import sao_paulo as sp
from testar_endereco import medir

logging.getLogger("pymodbus").setLevel(logging.ERROR)
PORTA, GATEWAY, INTRUSO, CICLO = 5020, "127.0.0.1", "127.0.0.2", 0.5
REGRAS = {1000001: "cliente fora da lista", 1000002: "escrita de host não autorizado", 1000003: "escrita no registrador de estado"}
# Critérios escritos antes de rodar.
CRITERIOS = {
    "S1": "O que o gateway grava depois do ataque (velocidade, estado, contador, qualidade) é igual ao de uma parada normal",
    "S2": "O Suricata dispara as três regras durante o ataque",
    "S3": "Nenhum alerta com origem no gateway, nem na operação nem na parada normal",
}


def agora():
    return datetime.now(timezone.utc)


class CLP:
    """Simulador do projeto, com uma diferença: lê o estado de volta do registrador, então uma escrita externa tem efeito."""

    def __init__(self):
        self.s = Sorter("sao-paulo", velocidade=NOMINAL["sao-paulo"], caixas=1000)
        self.ctx = ModbusServerContext(devices=ModbusDeviceContext(hr=ModbusSequentialDataBlock(0, [0] * (sp.TAMANHO + 1))), single=True)
        self.gravar()

    def gravar(self):
        self.ctx[0].setValues(3, 0, sp.registradores(self.s, agora()))

    def mudar(self, estado):
        """Parada ou partida normal, feita pelo programa do CLP."""
        self.s.estado, self.s.velocidade = estado, NOMINAL["sao-paulo"] * estado
        if not estado:
            self.s.ultima_parada = agora()
        self.gravar()

    async def ciclo(self):
        while True:
            await asyncio.sleep(CICLO)
            r = self.ctx[0].getValues(3, 0, sp.TAMANHO)
            self.s.estado = r[sp.REG_ESTADO]
            self.s.velocidade = 0.0 if r[0:2] == [0, 0] else NOMINAL["sao-paulo"]
            if self.s.estado:
                self.s.caixas += CAIXAS_POR_SEGUNDO["sao-paulo"] * CICLO
            self.gravar()


async def gateway(leituras):
    cli = AsyncModbusTcpClient(GATEWAY, port=PORTA, source_address=(GATEWAY, 0)); await cli.connect()
    corr = CorrecaoDeRelogio(sp.TZ)
    while True:
        r = await cli.read_holding_registers(0, count=sp.TAMANHO)
        t = agora()
        leituras.append((t, {a.sinal: (a.valor, a.qualidade) for a in modbus_sp.decodificar(r.registers, t, corr)}))
        await asyncio.sleep(CICLO)


async def atacar():
    cli = AsyncModbusTcpClient(GATEWAY, port=PORTA, source_address=(INTRUSO, 0)); await cli.connect()
    mapa = (await cli.read_holding_registers(0, count=sp.TAMANHO)).registers
    for r in (await cli.write_register(sp.REG_ESTADO, 0), await cli.write_registers(sp.REG_VELOCIDADE, [0, 0])):
        assert not r.isError(), r
    cli.close()
    return mapa


def alertas(eve):
    linhas = [json.loads(l) for l in eve.read_text().splitlines()] if eve.exists() else []
    return ([e for e in linhas if e["event_type"] == "alert"], [e["stats"] for e in linhas if e["event_type"] == "stats"])


def gravado(leituras, ini, fim):
    """O que chega ao banco: o modo ao vivo descarta ultima_parada. O contador entra como variação na janela."""
    janela = [l for t, l in leituras if ini <= t < fim]
    return {"velocidade": sorted({l["velocidade"] for l in janela}), "estado": sorted({l["estado"] for l in janela}),
            "caixas_na_janela": janela[-1]["caixas_total"][0] - janela[0]["caixas_total"][0],
            "qualidade": sorted({l["caixas_total"][1] for l in janela}), "leituras": len(janela)}


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="suricata-")); pcap = tmp / "captura.pcap"
    clp, leituras, marcos = CLP(), [], {}
    asyncio.create_task(StartAsyncTcpServer(context=clp.ctx, address=("127.0.0.1", PORTA)))
    cap = subprocess.Popen(["tcpdump", "-i", "lo", "-U", "-w", pcap, f"tcp port {PORTA}"], stderr=subprocess.DEVNULL)
    ids = subprocess.Popen(["suricata", "-c", AQUI / "suricata.yaml", "-S", AQUI / "modbus_sp.rules", "--af-packet=lo", "-l", tmp, "-k", "none"],
                           stdout=(tmp / "saida.txt").open("w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            await asyncio.sleep(0.5)
            saida = (tmp / "saida.txt").read_text()
            if ids.poll() is not None or "failed to start" in saida:
                raise RuntimeError(saida)
            if "Engine started" in saida:
                break
        else:
            raise RuntimeError((tmp / "saida.txt").read_text())
        tarefas = [asyncio.create_task(clp.ciclo()), asyncio.create_task(gateway(leituras))]
        marcos["operacao"] = agora(); await asyncio.sleep(8)
        marcos["parada_normal"] = agora(); clp.mudar(0); await asyncio.sleep(6)
        marcos["volta"] = agora(); clp.mudar(1); await asyncio.sleep(4)
        marcos["ataque"] = agora(); mapa = await atacar(); marcos["depois"] = agora(); await asyncio.sleep(6)
        marcos["fim"] = agora()
        for t in tarefas:
            if t.done():
                t.result()                       # gateway ou CLP que morreu no meio invalida o teste
            t.cancel()
        await asyncio.sleep(1)
    finally:
        for p in (ids, cap):
            p.terminate(); p.wait(30)

    al, stats = alertas(tmp / "eve.json")
    por_origem = {}
    for a in al:
        por_origem.setdefault(a["src_ip"], {}).setdefault(REGRAS[a["alert"]["signature_id"]], 0)
        por_origem[a["src_ip"]][REGRAS[a["alert"]["signature_id"]]] += 1
    folga = 0.6                                  # a primeira leitura depois da mudança
    apos = lambda k: datetime.fromtimestamp(marcos[k].timestamp() + folga, timezone.utc)
    normal, ataque = gravado(leituras, apos("parada_normal"), marcos["volta"]), gravado(leituras, apos("depois"), marcos["fim"])
    ult = {k: next(l.get("ultima_parada") for t, l in reversed(leituras) if t < marcos[k]) for k in ("volta", "fim")}
    hora = lambda u: datetime.fromtimestamp(round(u[0]), timezone.utc).isoformat()
    limpo = lambda d: {k: v for k, v in d.items() if k != "leituras"}
    no_ataque = {a["alert"]["signature_id"] for a in al if a["src_ip"] == INTRUSO}
    ok = {"S1": limpo(normal) == limpo(ataque), "S2": no_ataque == set(REGRAS), "S3": GATEWAY not in por_origem}
    shutil.copy(pcap, AQUI / "captura.pcap")
    versao = subprocess.run(["suricata", "-V"], capture_output=True, text=True).stdout.strip()
    res = {"rodado_em_utc": marcos["operacao"].isoformat(timespec="seconds"), "suricata": versao,
           "criterios": {k: {"criterio": CRITERIOS[k], "passou": ok[k]} for k in CRITERIOS},
           "scada": {"operacao": gravado(leituras, marcos["operacao"], marcos["parada_normal"]), "parada_normal": normal, "depois_do_ataque": ataque,
                     "parada_carimbada_pelo_clp": {"antes_do_ataque": hora(ult["volta"]), "depois_do_ataque": hora(ult["fim"])}},
           "mapa_lido_pelo_intruso": mapa,
           "suricata_alertas_por_origem": por_origem,
           "alertas": [{"hora": a["timestamp"], "origem": a["src_ip"], "regra": a["alert"]["signature"]} for a in al],
           "pacotes": {"vistos": stats[-1]["capture"]["kernel_packets"], "perdidos": stats[-1]["capture"]["kernel_drops"]} if stats else None,
           "formas_de_endereco": medir()}
    (AQUI / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    shutil.rmtree(tmp)
    return all(ok.values())


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
