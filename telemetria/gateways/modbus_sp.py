"""Gateway de São Paulo. Lê o CLP por Modbus TCP, desfaz a inversão de palavras e corrige o relógio do CLP."""
import struct
from datetime import datetime
from ..model import Amostra
from ..relogio import CorrecaoDeRelogio
from ..sites import sao_paulo as sp


def _relogio(regs, i):
    a, m, d, h, mi, s = regs[i:i + 6]
    return None if a == 0 else datetime(a, m, d, h, mi, s)


def decodificar(regs, agora_utc, correcao: CorrecaoDeRelogio):
    """agora_utc é o relógio do gateway, sincronizado por NTP. É ele que carimba as leituras cíclicas."""
    baixa, alta = regs[sp.REG_VELOCIDADE:sp.REG_VELOCIDADE + 2]
    vel = struct.unpack(">f", struct.pack(">HH", alta, baixa))[0]
    caixas = (regs[sp.REG_CAIXAS] << 16) | regs[sp.REG_CAIXAS + 1]
    correcao.medir(_relogio(regs, sp.REG_RELOGIO), agora_utc)
    out = [
        Amostra("sao-paulo", "velocidade", round(vel, 4), agora_utc, origem="gateway NTP"),
        Amostra("sao-paulo", "caixas_total", caixas, agora_utc, origem="gateway NTP"),
        Amostra("sao-paulo", "estado", regs[sp.REG_ESTADO], agora_utc, origem="gateway NTP"),
    ]
    parada = _relogio(regs, sp.REG_PARADA)
    if parada is not None:
        t = correcao.corrigir(parada)
        out.append(Amostra("sao-paulo", "ultima_parada", t.timestamp(), t, origem="relógio do CLP corrigido"))
    return out


def ingenuo(regs):
    """O que um integrador apressado faria: usa o relógio do CLP como se fosse a hora certa."""
    return _relogio(regs, sp.REG_RELOGIO)
