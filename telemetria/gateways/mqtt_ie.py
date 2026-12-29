"""Gateway da Irlanda. Converte pés por minuto, resolve a hora repetida e guarda mensagens quando o link cai."""
import json
from datetime import datetime
from ..model import Amostra
from ..relogio import ResolvedorDeHoraRepetida
from ..sites import irlanda as ie


class GatewayIrlanda:
    def __init__(self):
        self.resolvedor = ResolvedorDeHoraRepetida(ie.TZ)

    def decodificar(self, payload):
        m = json.loads(payload)
        local = datetime.fromisoformat(m["ts"])
        t, q = self.resolvedor.resolver(m["seq"], local)
        return [
            Amostra("irlanda", "velocidade", round(m["belt_speed_fpm"] / ie.FPM_POR_MS, 4), t, q, "origem, hora local resolvida"),
            Amostra("irlanda", "caixas_total", m["boxes"], t, q, "origem, hora local resolvida"),
            Amostra("irlanda", "estado", 1 if m["state"] == "RUNNING" else 0, t, q, "origem, hora local resolvida"),
        ]


class GuardaEReenvia:
    """Store and forward na borda. Com o link fora, guarda em ordem. Quando volta, despeja tudo."""

    def __init__(self):
        self.fila, self.maior_fila = [], 0

    def enviar(self, payload, link_ok, publicar):
        self.fila.append(payload)
        self.maior_fila = max(self.maior_fila, len(self.fila))
        if link_ok:
            enviados = list(self.fila)
            self.fila.clear()
            for p in enviados:
                publicar(p)
            return len(enviados)
        return 0
