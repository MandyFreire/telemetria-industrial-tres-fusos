"""Gera grafana/dashboards/visao-geral.json a partir de grafana/visao_geral_consultas.py.

Primeiro nível da navegação: os três sites numa tela. Um clique no quadro ou no nome do site abre o painel do supervisor.
"""
import json
from pathlib import Path
import visao_geral_consultas as q
from navegacao import LINKS

DS = {"uid": "pg-telemetria"}
CINZA, AMBAR, VERMELHO = "#4b5057", "#e0a800", "#c4162a"
OEE_ATENCAO, OEE_CRITICO = 85, 60       # 85 % é a referência usual de mercado; 60 % é escolha deste estudo
paineis = []


def alvo(sql, fmt="table"):
    return [{"refId": "A", "datasource": DS, "editorMode": "code", "format": fmt, "rawQuery": True, "rawSql": sql}]


def add(p, x, y, w, h):
    p.update({"id": len(paineis) + 1, "gridPos": {"x": x, "y": y, "w": w, "h": h}, "datasource": DS}); paineis.append(p)


def limiar(*passos):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in passos]}


def abrir(site):
    return [{"title": "Abrir o supervisor deste site", "url": f"/d/supervisor-turno?var-site={site}&${{__url_time_range}}", "targetBlank": False}]


def por_nome(nome, **props):
    return {"matcher": {"id": "byName", "options": nome}, "properties": [{"id": k.replace("__", "."), "value": v} for k, v in props.items()]}


OEE = limiar((None, VERMELHO), (OEE_CRITICO, AMBAR), (OEE_ATENCAO, "text"))
ESTADOS = [{"type": "value", "options": {n: {"text": n, "color": c, "index": i} for i, (n, c) in enumerate(
    [("RODANDO", CINZA), ("PLANEJADA", CINZA), ("PARADO", AMBAR), ("SEM DADO", VERMELHO)])}}]
# turno que ainda não fechou neste site: traço em cinza, e não em vermelho
VAZIO = [{"type": "special", "options": {"match": "null", "result": {"text": "-", "color": "#8e8e8e"}}}]

for i, (site, nome) in enumerate(q.SITES.items()):
    add({"type": "stat", "title": nome, "description": "Estado no fim do intervalo de tempo escolhido, que funciona como agora.",
         "targets": alvo(q.ESTADO.format(site=site)),
         "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": CINZA}, "links": abrir(site)},
                         "overrides": [por_nome("Estado", mappings=ESTADOS)]},
         "options": {"colorMode": "background_solid", "graphMode": "none", "textMode": "value_and_name", "orientation": "vertical",
                     "text": {"titleSize": 13, "valueSize": 19},
                     "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": "/.*/"}}}, i * 8, 0, 8, 4)
add({"type": "table", "title": "OEE do turno atual", "description":
     "OEE = Disponibilidade x Desempenho x Qualidade, do início do turno até agora. Parada planejada não conta como perda. "
     f"Âmbar abaixo de {OEE_ATENCAO} %, vermelho abaixo de {OEE_CRITICO} %.",
     "targets": alvo(q.OEE_TURNO),
     "fieldConfig": {"defaults": {"noValue": "Sem dado neste turno", "custom": {"align": "auto", "minWidth": 45}}, "overrides": [
         por_nome("site", custom__hidden=True),
         por_nome("Site", links=abrir("${__data.fields.site}")),
         por_nome("OEE %", decimals=1, thresholds=OEE, color={"mode": "thresholds"}, custom__cellOptions={"type": "color-text"})]
         + [por_nome(n, decimals=1) for n in ("Disponibilidade %", "Desempenho %", "Qualidade %")]},
     "options": {"cellHeight": "sm"}}, 0, 4, 24, 6)
add({"type": "table", "title": "OEE por turno fechado, 7 dias (%)", "description": "Turno e data na hora local de cada site.",
     "targets": alvo(q.OEE_HISTORICO),
     "fieldConfig": {"defaults": {"mappings": VAZIO, "decimals": 1, "custom": {"minWidth": 45}}, "overrides": [
         por_nome(n, thresholds=OEE, color={"mode": "thresholds"}, custom__cellOptions={"type": "color-text"}) for n in q.SITES.values()]}}, 0, 10, 12, 10)
add({"type": "table", "title": "Alarmes de operação ativos", "targets": alvo(q.ALARMES),
     "description": "Sorter parado há mais de 2 min, no-read acima de 1 % na última hora ou dado atrasado.",
     "fieldConfig": {"defaults": {"noValue": "Nenhum alarme ativo"}, "overrides": [
         por_nome("Alarme", custom__cellOptions={"type": "color-text"}, color={"mode": "fixed", "fixedColor": VERMELHO}),
         por_nome("Site", custom__width=90)]}}, 12, 10, 12, 10)
add({"type": "text", "options": {"mode": "markdown", "content":
     "Projeto didático, dados simulados. Metas e capacidades são exemplo ilustrativo. O painel abre em 31/10/2027 às 01:35 UTC, "
     "cinco minutos depois da queda do WMS central, que parou os três sites."}}, 0, 20, 24, 2)

dash = {"uid": "visao-geral", "title": "Visão geral dos três sites", "tags": ["didatico", "oee", "utc"],
        "timezone": "browser", "editable": True, "schemaVersion": 39, "version": 1,
        "time": {"from": "2027-10-30T01:35:00.000Z", "to": "2027-10-31T01:35:00.000Z"}, "links": LINKS, "panels": paineis}
saida = Path(__file__).parent / "dashboards" / "visao-geral.json"
saida.write_text(json.dumps(dash, ensure_ascii=False, indent=2))
print(saida, len(paineis), "painéis")
