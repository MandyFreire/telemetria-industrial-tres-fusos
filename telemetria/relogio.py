"""Tudo o que é difícil com tempo fica aqui: hora local sem fuso, horário de verão e relógio de CLP adiantado."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


class HoraInexistente(ValueError):
    """Hora local que o relógio pulou na entrada do horário de verão."""


def existe(local_naive, tz):
    """Na entrada do horário de verão o relógio pula uma hora. Uma hora local desse intervalo não existe."""
    z = ZoneInfo(tz)
    ida_volta = local_naive.replace(tzinfo=z).astimezone(timezone.utc).astimezone(z).replace(tzinfo=None)
    return ida_volta == local_naive


def ambigua(local_naive, tz):
    """Na saída do horário de verão uma hora se repete. A mesma hora local existe duas vezes."""
    z = ZoneInfo(tz)
    a = local_naive.replace(tzinfo=z, fold=0).utcoffset()
    b = local_naive.replace(tzinfo=z, fold=1).utcoffset()
    return a != b


def local_para_utc(local_naive, tz, fold=0):
    if not existe(local_naive, tz):
        raise HoraInexistente(f"{local_naive} não existe em {tz}")
    return local_naive.replace(tzinfo=ZoneInfo(tz), fold=fold).astimezone(timezone.utc)


class ResolvedorDeHoraRepetida:
    """Resolve a hora repetida da saída do horário de verão usando o número de sequência da mensagem.

    A sequência só cresce. Se ela cresce e a hora local volta para trás, a mensagem já está
    na segunda passagem da hora repetida (fold=1). Limite: se a primeira mensagem que o gateway
    vê já cai dentro da hora repetida, não há como saber. Nesse caso a amostra sai UNCERTAIN.
    A solução de verdade é a origem mandar o offset junto (ISO 8601 com +01:00 ou +00:00).
    """

    def __init__(self, tz):
        self.tz = tz
        self.ultimo = None            # (seq, local_naive, utc)

    def resolver(self, seq, local_naive):
        if not ambigua(local_naive, self.tz):
            u = local_para_utc(local_naive, self.tz)
            self.ultimo = (seq, local_naive, u)
            return u, "GOOD"
        if self.ultimo is None:
            u = local_para_utc(local_naive, self.tz, fold=0)
            self.ultimo = (seq, local_naive, u)
            return u, "UNCERTAIN"
        s0, l0, u0 = self.ultimo
        candidatos = [local_para_utc(local_naive, self.tz, f) for f in (0, 1)]
        # entre os dois candidatos, o que fica depois do último UTC e mais perto do avanço esperado da sequência
        depois = [c for c in candidatos if c >= u0] if seq > s0 else [c for c in candidatos if c <= u0]
        u = min(depois or candidatos, key=lambda c: abs((c - u0).total_seconds()))
        self.ultimo = (seq, local_naive, u)
        return u, "GOOD"


class CorrecaoDeRelogio:
    """CLP sem NTP. O gateway lê o relógio do CLP e compara com o próprio relógio, que é sincronizado."""

    def __init__(self, tz):
        self.tz = tz
        self.offset = None            # relógio do CLP menos a hora certa

    def medir(self, relogio_clp_local, agora_utc):
        clp_utc = local_para_utc(relogio_clp_local, self.tz)
        self.offset = clp_utc - agora_utc
        return self.offset

    def corrigir(self, carimbo_clp_local):
        if self.offset is None:
            raise RuntimeError("meça o offset antes de corrigir")
        return local_para_utc(carimbo_clp_local, self.tz) - self.offset
