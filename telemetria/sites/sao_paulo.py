"""São Paulo. CLP legado falando Modbus TCP, relógio interno sem NTP e 7 minutos adiantado."""
import struct
from datetime import timedelta
from zoneinfo import ZoneInfo

TZ = "America/Sao_Paulo"
DERIVA = timedelta(minutes=7)
# Mapa de registradores (holding registers)
REG_VELOCIDADE = 0      # float32 com as duas palavras invertidas (palavra baixa primeiro)
REG_CAIXAS = 2          # uint32, palavra alta primeiro
REG_ESTADO = 4          # 0 parado, 1 rodando
REG_RELOGIO = 5         # ano, mês, dia, hora, minuto, segundo, hora local do CLP
REG_PARADA = 11         # carimbo da última parada, no relógio do CLP
TAMANHO = 17


def float_palavras_invertidas(x):
    alta, baixa = struct.unpack(">HH", struct.pack(">f", x))
    return [baixa, alta]


def hora_local_clp(t_utc):
    """O que o relógio do CLP mostra: hora de São Paulo mais a deriva."""
    return (t_utc + DERIVA).astimezone(ZoneInfo(TZ)).replace(tzinfo=None)


def relogio_regs(local):
    return [local.year, local.month, local.day, local.hour, local.minute, local.second]


def registradores(sorter, t_utc):
    regs = [0] * TAMANHO
    regs[REG_VELOCIDADE:REG_VELOCIDADE + 2] = float_palavras_invertidas(sorter.velocidade)
    c = int(sorter.caixas)
    regs[REG_CAIXAS:REG_CAIXAS + 2] = [c >> 16, c & 0xFFFF]
    regs[REG_ESTADO] = sorter.estado
    regs[REG_RELOGIO:REG_RELOGIO + 6] = relogio_regs(hora_local_clp(t_utc))
    if sorter.ultima_parada is not None:
        regs[REG_PARADA:REG_PARADA + 6] = relogio_regs(hora_local_clp(sorter.ultima_parada))
    return regs
