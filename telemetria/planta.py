"""Verdade de referência: o que acontece de fato nos três sorters, em UTC. Só o simulador enxerga isto."""
from dataclasses import dataclass, field
from datetime import timedelta
from .model import utc

INICIO = utc(2027, 10, 31, 0, 30, 0)
FIM = utc(2027, 10, 31, 2, 30, 0)
PASSO = timedelta(seconds=5)
# Incidente comum aos três sites: o WMS central fica fora do ar e os três sorters param juntos.
WMS_FORA = (utc(2027, 10, 31, 1, 30, 0), utc(2027, 10, 31, 1, 40, 0))
NOMINAL = {"sao-paulo": 2.0, "irlanda": 1.8, "mexico": 2.2}   # m/s
CAIXAS_POR_SEGUNDO = {"sao-paulo": 1.5, "irlanda": 1.2, "mexico": 1.8}


@dataclass
class Sorter:
    site: str
    velocidade: float = 0.0
    caixas: float = 0.0
    estado: int = 1
    ultima_parada: object = None
    historico: list = field(default_factory=list)

    def passo(self, t):
        parado = WMS_FORA[0] <= t < WMS_FORA[1]
        alvo = 0.0 if parado else NOMINAL[self.site]
        if parado and self.estado == 1:
            self.ultima_parada = t
        self.estado = 0 if parado else 1
        # rampa de 0,4 m/s por segundo, como um inversor com rampa configurada
        dv = 0.4 * PASSO.total_seconds()
        self.velocidade = min(alvo, self.velocidade + dv) if alvo > self.velocidade else max(alvo, self.velocidade - dv)
        if not parado:
            self.caixas += CAIXAS_POR_SEGUNDO[self.site] * PASSO.total_seconds() * self.velocidade / NOMINAL[self.site]
        self.historico.append((t, self.velocidade, int(self.caixas), self.estado))


def instantes():
    t = INICIO
    while t < FIM:
        yield t
        t += PASSO
