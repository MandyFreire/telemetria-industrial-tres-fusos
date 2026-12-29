"""Gera grafana/dashboards/plantao.json, a tela do plantão de TI e OT. Lê tudo do Zabbix, pelo plugin alexanderzobnin-zabbix-app.

O supervisor pergunta se a operação vai bem. O plantão pergunta se o dado que chega é confiável.
"""
import json
from pathlib import Path
from navegacao import LINKS

DS = {"type": "alexanderzobnin-zabbix-datasource", "uid": "zabbix-tres-fusos"}
GRUPO = "Sorters"                    # o grupo criado por zabbix/configurar.py. Deixa de fora o host "Zabbix server" que vem de fábrica
CINZA, AMBAR, VERMELHO = "#4b5057", "#e0a800", "#c4162a"      # cinza mais escuro que o dos outros painéis, para não brilhar no fundo escuro
# Mesma ideia dos outros painéis: cor só para o que pede ação. Alta em vermelho, média em âmbar, aviso em amarelo apagado
SEVERIDADES = [(0, "Não classificada", CINZA), (1, "Informação", CINZA), (2, "Aviso", "#a08a3c"),
               (3, "Média", AMBAR), (4, "Alta", VERMELHO), (5, "Desastre", VERMELHO)]
paineis = []


def f(x=""):
    return {"filter": x}


def add(p, x, y, w, h):
    p.update({"id": len(paineis) + 1, "gridPos": {"x": x, "y": y, "w": w, "h": h}}); paineis.append(p)


def problemas(titulo, mostrar, status, linhas):
    alvo = {"refId": "A", "datasource": DS, "queryType": "5", "showProblems": mostrar, "group": f(GRUPO), "host": f("/.*/"),
            "application": f(), "trigger": f(), "tags": f(), "proxy": f(),
            "options": {"minSeverity": 0, "sortProblems": "severity" if mostrar == "problems" else "lastchange", "acknowledged": 2,
                        "hostsInMaintenance": False, "hostProxy": False, "limit": 100, "useTimeRange": mostrar == "history"}}
    return {"type": "alexanderzobnin-zabbix-triggers-panel", "title": titulo, "datasource": DS, "targets": [alvo],
            "options": {"schemaVersion": 8, "layout": "table", "hostField": False, "severityField": True, "statusField": status,
                        "descriptionField": True, "ageField": True, "ackField": True, "showTags": False, "opdataField": False,
                        "sortProblems": alvo["options"]["sortProblems"], "pageSize": linhas, "fontSize": "110%", "problemTimeline": True,
                        "customLastChangeFormat": True, "lastChangeFormat": "DD/MM HH:mm:ss", "resizedColumns": [],
                        "okEventColor": CINZA, "ackEventColor": CINZA,
                        "triggerSeverity": [{"priority": p, "severity": n, "color": c, "show": True} for p, n, c in SEVERIDADES]}}


def valores(titulo, item, renomear, passos, unidade="none", mapa=None):
    """Um quadrinho por item do Zabbix cujo nome casa com o filtro."""
    alvo = {"refId": "A", "datasource": DS, "queryType": "0", "resultFormat": "time_series", "group": f(GRUPO), "host": f("/.*/"),
            "application": f(), "itemTag": f(), "item": f(item), "functions": [], "options": {"showDisabledItems": False}}
    return {"type": "stat", "title": titulo, "datasource": DS, "targets": [alvo],
            "transformations": [{"id": "renameByRegex", "options": {"regex": renomear, "renamePattern": "$1"}}],
            "fieldConfig": {"defaults": {"unit": unidade, "decimals": 0, "mappings": mapa or [], "color": {"mode": "thresholds"}, "noValue": "SEM DADO",
                                         "thresholds": {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in passos]}}, "overrides": []},
            "options": {"colorMode": "background_solid", "graphMode": "none", "textMode": "value_and_name", "text": {"titleSize": 14, "valueSize": 26},
                        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}}


def texto(opcoes):
    return [{"type": "value", "options": {k: {"text": t, "color": c, "index": i} for i, (k, t, c) in enumerate(opcoes)}}]


add(problemas("Problemas abertos agora", "problems", False, 10), 0, 0, 24, 10)
add(valores("O dado está vivo?", "/, dado congelado/", "(.*), dado congelado.*", [(None, CINZA), (1, VERMELHO)],
            mapa=texto([("0", "NORMAL", CINZA), ("1", "CONGELADO", VERMELHO)])), 0, 10, 12, 4)
add(valores("Atraso do último dado", "/, atraso do último dado/", "(.*), atraso.*", [(None, CINZA), (180, AMBAR)], "s"), 12, 10, 12, 4)
add(problemas("O que abriu e fechou no período", "history", True, 10), 0, 14, 24, 11)

# daqui para os outros, sem levar o horário: o plantão é ao vivo e a semana simulada é de 2027
VOLTA = [{**l, "keepTime": False} for l in LINKS]
dash = {"uid": "plantao", "title": "Plantão, problemas do Zabbix", "tags": ["didatico", "plantao", "zabbix"],
        "timezone": "browser", "editable": True, "schemaVersion": 39, "version": 1, "refresh": "30s",
        "time": {"from": "now-6h", "to": "now"}, "links": VOLTA, "panels": paineis}
saida = Path(__file__).parent / "dashboards" / "plantao.json"
saida.write_text(json.dumps(dash, ensure_ascii=False, indent=2))
print(saida, len(paineis), "painéis")
