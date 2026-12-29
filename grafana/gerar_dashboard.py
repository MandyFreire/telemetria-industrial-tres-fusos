"""Gera grafana/dashboards/tres-fusos.json a partir de grafana/consultas.py."""
import json
from pathlib import Path
import consultas as q
from navegacao import LINKS

DS = {"uid": "pg-telemetria"}
CINZA, AMBAR, VERMELHO = "#8e8e8e", "#e0a800", "#c4162a"
# Tela de alto desempenho (ISA-101): cinza quando está normal, cor só quando algo pede atenção
MAPA_ESTADO = [{"type": "value", "options": {
    "1": {"text": "RODANDO", "color": CINZA, "index": 0},
    "0": {"text": "PARADO", "color": AMBAR, "index": 1},
    "2": {"text": "FALHA", "color": VERMELHO, "index": 2}}}]


# o México manda uma amostra a cada 30 s e os outros a cada 5 s: liga os pontos até 90 s, acima disso é buraco de verdade
BURACO_MS = 90_000


def alvo(sql, fmt="time_series", ref="A"):
    return {"refId": ref, "datasource": DS, "editorMode": "code", "format": fmt, "rawQuery": True, "rawSql": sql}


paineis, pid = [], 1


def add(p, x, y, w, h):
    global pid
    p.update({"id": pid, "gridPos": {"x": x, "y": y, "w": w, "h": h}, "datasource": DS})
    paineis.append(p); pid += 1


add({"type": "text", "title": "", "options": {"mode": "markdown", "content":
     "**Guardado em UTC, mostrado na sua hora.** O fuso do painel segue o navegador de quem olha. "
     "Projeto didático, dados simulados."}}, 0, 0, 24, 2)
for i, (site, nome) in enumerate(q.SITES.items()):
    add({"type": "stat", "title": f"{nome}, estado agora",
         "targets": [alvo(q.ESTADO_AGORA.format(site=site))],
         "fieldConfig": {"defaults": {"mappings": MAPA_ESTADO, "color": {"mode": "fixed", "fixedColor": CINZA}}, "overrides": []},
         "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}},
        i * 8, 2, 8, 4)
add({"type": "state-timeline", "title": "Estado dos três sorters, no mesmo relógio",
     "targets": [alvo(q.ESTADO_LINHA_DO_TEMPO)],
     "fieldConfig": {"defaults": {"mappings": MAPA_ESTADO, "color": {"mode": "fixed", "fixedColor": CINZA},
                                  "custom": {"spanNulls": BURACO_MS}}, "overrides": []},
     "options": {"showValue": "never", "mergeValues": True, "rowHeight": 0.8}}, 0, 6, 24, 7)
add({"type": "timeseries", "title": "Velocidade da esteira (m/s)",
     "targets": [alvo(q.VELOCIDADE)],
     "fieldConfig": {"defaults": {"unit": "velocityms", "custom": {"lineWidth": 2, "fillOpacity": 0, "spanNulls": BURACO_MS},
                                  "color": {"mode": "palette-classic"}}, "overrides": []}}, 0, 13, 16, 8)
add({"type": "table", "title": "Tempo parado na janela", "targets": [alvo(q.MINUTOS_PARADO, "table")]}, 16, 13, 8, 4)
add({"type": "table", "title": "Caixas na janela", "targets": [alvo(q.CAIXAS, "table")]}, 16, 17, 8, 4)
add({"type": "table", "title": "Qualidade e origem do carimbo de tempo", "targets": [alvo(q.QUALIDADE, "table")]}, 0, 21, 24, 6)

dash = {
    "uid": "tres-fusos", "title": "Telemetria em três fusos", "tags": ["didatico", "opc-ua", "utc"],
    "timezone": "browser", "editable": True, "schemaVersion": 39, "version": 1, "refresh": "",
    "time": {"from": "2027-10-31T00:30:00.000Z", "to": "2027-10-31T02:30:00.000Z"},
    "links": LINKS, "panels": paineis,
}
saida = Path(__file__).parent / "dashboards" / "tres-fusos.json"
saida.write_text(json.dumps(dash, ensure_ascii=False, indent=2))
print(saida, len(paineis), "painéis")
