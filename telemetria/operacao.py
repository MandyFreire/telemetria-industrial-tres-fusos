"""Uma semana de operação dos três sorters, minuto a minuto, para o painel do supervisor do turno.

Valores de meta, taxas de falha e causas são inventados para o estudo (exemplo ilustrativo).
A verdade fica aqui em UTC. Cada site depois codifica do seu jeito e o gateway normaliza.
"""
import random
from dataclasses import dataclass, field
from datetime import timedelta
from .model import utc

INICIO = utc(2027, 10, 25, 6, 0)
FIM = utc(2027, 11, 1, 6, 0)
MINUTO = timedelta(minutes=1)
TAXA = {"sao-paulo": 1.5, "irlanda": 1.2, "mexico": 1.8}            # caixas por segundo rodando
META_H = {"sao-paulo": 5200, "irlanda": 4200, "mexico": 6250}        # caixas por hora, cerca de 97 % do nominal
CAUSAS = ["Esteira travada", "Rampa cheia", "Falha do leitor", "WMS fora", "Parada planejada"]
# (média de ocorrências por dia, duração mínima e máxima em minutos)
PERFIL = {"Esteira travada": (2.0, 2, 7), "Rampa cheia": (3.0, 1, 3), "Falha do leitor": (0.3, 6, 15)}
WMS = (utc(2027, 10, 31, 1, 30), utc(2027, 10, 31, 1, 40))           # o mesmo incidente comum do cenário de 2 h
# México, o leitor vai sujando e o no-read sobe até alguém limpar
MX_SUJEIRA = (utc(2027, 10, 29, 12, 0), utc(2027, 10, 31, 14, 0))


@dataclass
class Parada:
    site: str
    inicio: object
    fim: object
    causa: str

    @property
    def minutos(self):
        return (self.fim - self.inicio).total_seconds() / 60


@dataclass
class Minuto:
    site: str
    ts: object
    lidas: int
    no_read: int
    desvio_falho: int
    rampa_cheia: int
    rodando_s: int


@dataclass
class Semana:
    minutos: list = field(default_factory=list)
    paradas: list = field(default_factory=list)


def taxa_no_read(site, t):
    base = 0.004
    if site == "mexico" and MX_SUJEIRA[0] <= t < MX_SUJEIRA[1]:
        f = (t - MX_SUJEIRA[0]) / (MX_SUJEIRA[1] - MX_SUJEIRA[0])
        return base + f * 0.021                                       # chega a 2,5 %
    return base


def gerar(semente=7):
    rnd = random.Random(semente)
    sem = Semana()
    dias = (FIM - INICIO).days
    for site in TAXA:
        eventos = []
        for causa, (por_dia, dmin, dmax) in PERFIL.items():
            for _ in range(int(rnd.gauss(por_dia * dias, (por_dia * dias) ** 0.5))):
                ini = INICIO + timedelta(minutes=rnd.randrange(int((FIM - INICIO).total_seconds() // 60) - dmax))
                eventos.append(Parada(site, ini, ini + timedelta(minutes=rnd.randint(dmin, dmax)), causa))
        eventos.append(Parada(site, *WMS, "WMS fora"))
        # manutenção planejada, 1 h na quarta 27/10 às 10:00 UTC (didático, igual para os três)
        eventos.append(Parada(site, utc(2027, 10, 27, 10, 0), utc(2027, 10, 27, 11, 0), "Parada planejada"))
        if site == "mexico":
            eventos.append(Parada(site, MX_SUJEIRA[1], MX_SUJEIRA[1] + timedelta(minutes=12), "Falha do leitor"))
        # sem sobreposição: uma parada que começa durante outra é descartada
        eventos.sort(key=lambda p: p.inicio)
        limpas = []
        for p in eventos:
            if not limpas or p.inicio >= limpas[-1].fim:
                limpas.append(p)
        sem.paradas += limpas
        parado = {}
        for p in limpas:
            t = p.inicio
            while t < p.fim:
                parado[t] = p.causa
                t += MINUTO
        t = INICIO
        while t < FIM:
            if t in parado:
                sem.minutos.append(Minuto(site, t, 0, 0, 0, 0, 0))
            else:
                total = max(0, int(rnd.gauss(TAXA[site] * 60, TAXA[site] * 60 * 0.05)))
                nr = sum(1 for _ in range(total) if rnd.random() < taxa_no_read(site, t))
                df = sum(1 for _ in range(total) if rnd.random() < 0.002)
                rc = rnd.choice([0, 0, 0, 1])
                sem.minutos.append(Minuto(site, t, total - nr, nr, df, rc, 60))
            t += MINUTO
    return sem
