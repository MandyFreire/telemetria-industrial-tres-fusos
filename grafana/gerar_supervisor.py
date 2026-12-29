"""Gera grafana/dashboards/supervisor-turno.json a partir de grafana/supervisor_consultas.py."""
import json
from pathlib import Path
import supervisor_consultas as q
from navegacao import LINKS

DS = {"uid": "pg-telemetria"}
CINZA, AMBAR, VERMELHO = "#8e8e8e", "#e0a800", "#c4162a"
QUADRO = "#4b5057"                                 # fundo dos quadros: cinza mais escuro, para o que pede atenção sobressair
ESTREITA = {"custom": {"minWidth": 45}}             # deixa todas as colunas caberem no quadro
paineis, pid = [], 1


def alvo(sql, fmt="table"):
    return [{"refId": "A", "datasource": DS, "editorMode": "code", "format": fmt, "rawQuery": True, "rawSql": sql}]


def add(p, x, y, w, h):
    global pid
    p.update({"id": pid, "gridPos": {"x": x, "y": y, "w": w, "h": h}, "datasource": DS}); paineis.append(p); pid += 1


def limiar(*passos):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in passos]}


def largura(coluna, px):
    return {"matcher": {"id": "byName", "options": coluna}, "properties": [{"id": "custom.width", "value": px}]}


META = {"matcher": {"id": "byName", "options": "% da meta até agora"},
        "properties": [{"id": "thresholds", "value": limiar((None, VERMELHO), (90, AMBAR), (100, QUADRO))},
                       {"id": "unit", "value": "percent"}]}
HORAS = {"matcher": {"id": "byRegexp", "options": "Duração real.*|Horas"},
         "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"8": {"color": QUADRO, "index": 0}}},
                                                       {"type": "range", "options": {"from": 0, "to": 7.99, "result": {"color": AMBAR, "index": 1}}},
                                                       {"type": "range", "options": {"from": 8.01, "to": 24, "result": {"color": AMBAR, "index": 2}}}]}]}

add({"type": "text", "options": {"mode": "markdown", "content":
     "**Supervisor do turno.** O turno é fechado na hora local do site; o dado é guardado em UTC. "
     "Na troca de horário de verão o turno da noite tem 9 h ou 7 h, e a meta acompanha. "
     "Metas, taxas e causas são exemplo ilustrativo."}}, 0, 0, 24, 2)
add({"type": "stat", "title": "Turno atual", "targets": alvo(q.TURNO_ATUAL),
     "fieldConfig": {"defaults": {"color": {"mode": "thresholds"}, "thresholds": limiar((None, QUADRO))}, "overrides": [META, HORAS]},
     "options": {"colorMode": "background_solid", "graphMode": "none", "textMode": "value_and_name", "text": {"titleSize": 13, "valueSize": 20},
                 "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": "/.*/"}}}, 0, 2, 24, 4)
add({"type": "table", "title": "Alarmes ativos", "targets": alvo(q.ALARMES),
     "fieldConfig": {"defaults": {"noValue": "Nenhum alarme ativo", **ESTREITA}, "overrides": [{"matcher": {"id": "byName", "options": "Alarme"},
        "properties": [{"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
                       {"id": "color", "value": {"mode": "fixed", "fixedColor": VERMELHO}}]}]}}, 0, 6, 9, 5)
add({"type": "barchart", "title": "Paradas do turno por causa (minutos)", "targets": alvo(q.PARADAS_POR_CAUSA),
     # a consulta traz também o número de ocorrências, que não cabe no eixo de minutos
     "transformations": [{"id": "organize", "options": {"excludeByName": {"Ocorrências": True}}}],
     "fieldConfig": {"defaults": {"noValue": "Sem paradas no turno", "min": 0, "color": {"mode": "fixed", "fixedColor": AMBAR}}, "overrides": []},
     "options": {"orientation": "horizontal", "xField": "Causa", "showValue": "always"}}, 9, 6, 6, 5)
add({"type": "table", "title": "Paradas do turno", "targets": alvo(q.PARADAS_LISTA),
     "fieldConfig": {"defaults": {"noValue": "Sem paradas no turno", **ESTREITA}, "overrides": [
         largura("Início (local)", 98), largura("Fim (local)", 115), largura("Minutos", 76)]}}, 15, 6, 9, 5)
add({"type": "timeseries", "title": "Caixas por hora contra a meta, últimas 24 horas completas", "targets": alvo(q.CAIXAS_POR_HORA, "time_series"),
     "fieldConfig": {"defaults": {"min": 0, "color": {"mode": "fixed", "fixedColor": CINZA}, "custom": {"drawStyle": "bars", "fillOpacity": 80}},
                     "overrides": [{"matcher": {"id": "byName", "options": "Meta por hora"},
                                    "properties": [{"id": "custom.drawStyle", "value": "line"}, {"id": "custom.lineWidth", "value": 2},
                                                   {"id": "custom.fillOpacity", "value": 0},
                                                   {"id": "color", "value": {"mode": "fixed", "fixedColor": "#d8d9da"}},
                                                   {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [8, 6]}}]}]}}, 0, 11, 14, 8)
add({"type": "timeseries", "title": "No-read e desvio não executado (%), a cada 15 min",
     "targets": alvo(q.QUALIDADE_DA_SEPARACAO, "time_series"),
     "fieldConfig": {"defaults": {"unit": "percent", "custom": {"thresholdsStyle": {"mode": "line+area"}},
                                  "thresholds": limiar((None, "transparent"), (1, "#f2cc0c33"))}, "overrides": []}}, 14, 11, 10, 8)
add({"type": "table", "title": "Últimos turnos, 7 dias", "targets": alvo(q.HISTORICO_TURNOS),
     "fieldConfig": {"defaults": {**ESTREITA}, "overrides": [
         largura("Maior causa", 130), largura("Dia", 60), largura("Turno", 70),
         {"matcher": {"id": "byName", "options": "% da meta"},
          "properties": [{"id": "custom.cellOptions", "value": {"type": "color-text"}},
                         {"id": "thresholds", "value": limiar((None, VERMELHO), (90, AMBAR), (100, CINZA))}]},
         {"matcher": {"id": "byName", "options": "Horas"},
          "properties": [{"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}}] + HORAS["properties"]}]}}, 0, 19, 16, 9)
add({"type": "stat", "title": "Saúde do dado", "targets": alvo(q.SAUDE_DO_DADO),
     "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "text"}}, "overrides": []},
     "options": {"colorMode": "none", "graphMode": "none", "textMode": "value_and_name", "orientation": "horizontal", "text": {"titleSize": 13, "valueSize": 16},
                 "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": "/.*/"}}}, 16, 19, 8, 9)

dash = {
    "uid": "supervisor-turno", "title": "Supervisor do turno, sorter", "tags": ["didatico", "turno", "utc"],
    "timezone": "browser", "editable": True, "schemaVersion": 39, "version": 1,
    "time": {"from": "2027-10-30T05:00:00.000Z", "to": "2027-10-31T05:00:00.000Z"},
    "templating": {"list": [{"type": "custom", "name": "site", "label": "Site",
                             "query": "sao-paulo,irlanda,mexico", "current": {"text": "irlanda", "value": "irlanda"},
                             "options": [{"text": s, "value": s, "selected": s == "irlanda"} for s in ("sao-paulo", "irlanda", "mexico")]}]},
    "links": LINKS, "panels": paineis,
}
out = Path(__file__).parent / "dashboards" / "supervisor-turno.json"
out.write_text(json.dumps(dash, ensure_ascii=False, indent=2)); print(out, len(paineis), "painéis")
