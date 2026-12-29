"""Irlanda. Equipamento de fabricante americano, velocidade em pés por minuto, publicado por Node-RED em MQTT.

O timestamp sai em hora local sem offset, e é o único site com horário de verão.
"""
import json
from zoneinfo import ZoneInfo

TZ = "Europe/Dublin"
FPM_POR_MS = 196.850394          # 1 m/s em pés por minuto
TOPICO = "irlanda/sorter01/telemetria"


def mensagem(seq, sorter, t_utc):
    local = t_utc.astimezone(ZoneInfo(TZ)).replace(tzinfo=None)
    return json.dumps({
        "seq": seq,
        "ts": local.isoformat(timespec="seconds"),         # sem offset, como muito Node-RED faz
        "belt_speed_fpm": round(sorter.velocidade * FPM_POR_MS, 2),
        "boxes": int(sorter.caixas),
        "state": "RUNNING" if sorter.estado else "STOPPED",
    }).encode()
