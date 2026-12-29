"""Formato comum depois da normalização."""
from dataclasses import dataclass, field
from datetime import datetime, timezone

SITES = {
    "sao-paulo": "America/Sao_Paulo",
    "irlanda": "Europe/Dublin",
    "mexico": "America/Mexico_City",
}
UNIDADES = {"velocidade": "m/s", "caixas_total": "caixas", "estado": "0 parado, 1 rodando, 2 falha", "ultima_parada": "UTC"}


@dataclass(frozen=True)
class Amostra:
    site: str
    sinal: str
    valor: float
    ts_utc: datetime
    qualidade: str = "GOOD"          # GOOD, UNCERTAIN, BAD, como no OPC UA e no SiteWise
    origem: str = ""                 # de onde veio o carimbo de tempo

    def __post_init__(self):
        if self.ts_utc.tzinfo is None or self.ts_utc.utcoffset().total_seconds() != 0:
            raise ValueError("ts_utc precisa estar em UTC")

    @property
    def tag(self):
        return f"{self.site}/sorter01/{self.sinal}"

    @property
    def unidade(self):
        return UNIDADES[self.sinal]


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)
