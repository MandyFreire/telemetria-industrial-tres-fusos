"""Entrada do horário de verão na Irlanda, 28/03/2027. Às 01:00 UTC o relógio local pula de 01:00 para 02:00."""
from datetime import timedelta
from telemetria.planta import Sorter
from telemetria.sites import irlanda as ie
from telemetria.gateways.mqtt_ie import GatewayIrlanda
from telemetria.model import utc
import json


def test_virada_de_marco_sem_buraco_nem_hora_inventada():
    s, g = Sorter("irlanda"), GatewayIrlanda()
    s.velocidade, s.caixas = 1.8, 1000
    t, seq, saidas, locais = utc(2027, 3, 28, 0, 30), 0, [], []
    while t < utc(2027, 3, 28, 1, 30):
        seq += 1
        p = ie.mensagem(seq, s, t)
        locais.append(json.loads(p)["ts"])
        saidas.append(g.decodificar(p)[0].ts_utc)
        t += timedelta(seconds=5)
    # na hora local, nenhuma mensagem entre 01:00 e 01:59 (essa hora não existe nesse dia)
    assert not any(l.startswith("2027-03-28T01:") for l in locais)
    # em UTC a série é contínua, de 5 em 5 segundos, sem buraco de 1 hora
    passos = {(b - a).total_seconds() for a, b in zip(saidas, saidas[1:])}
    assert passos == {5.0}
