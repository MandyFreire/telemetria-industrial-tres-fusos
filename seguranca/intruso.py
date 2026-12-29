"""O intruso simulado. Só fala com o CLP deste projeto, na própria máquina (127.0.0.1:5020), saindo de 127.0.0.2.

    docker compose exec simulador python seguranca/intruso.py              # lê o mapa, zera estado e velocidade
    docker compose exec simulador python seguranca/intruso.py --desfazer   # devolve o estado para rodando
"""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pymodbus.client import AsyncModbusTcpClient

from telemetria.sites import sao_paulo as sp

CLP, PORTA, INTRUSO = "127.0.0.1", 5020, "127.0.0.2"


async def atacar(desfazer=False):
    cli = AsyncModbusTcpClient(CLP, port=PORTA, source_address=(INTRUSO, 0))
    if not await cli.connect():
        raise SystemExit(f"nenhum CLP simulado em {CLP}:{PORTA}")
    mapa = (await cli.read_holding_registers(0, count=sp.TAMANHO)).registers
    escritas = [(sp.REG_ESTADO, [1])] if desfazer else [(sp.REG_ESTADO, [0]), (sp.REG_VELOCIDADE, [0, 0])]
    for endereco, valores in escritas:
        r = await (cli.write_register(endereco, valores[0]) if len(valores) == 1 else cli.write_registers(endereco, valores))
        assert not r.isError(), r
    cli.close()
    return mapa


if __name__ == "__main__":
    mapa = asyncio.run(atacar("--desfazer" in sys.argv))
    print("estado antes:", mapa[sp.REG_ESTADO], "| escrito:", 1 if "--desfazer" in sys.argv else 0)
