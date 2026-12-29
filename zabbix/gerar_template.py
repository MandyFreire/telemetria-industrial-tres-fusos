"""Gera zabbix/template_telemetria_tres_fusos.yaml no formato de exportação do Zabbix 7.0.

UUIDs determinísticos (hash uuid5 do nome), para o arquivo não mudar a cada geração. Saem com a marca da versão 4,
porque o Zabbix recusa a importação de qualquer outra versão ("UUIDv4 is expected").
"""
import uuid
from pathlib import Path
import yaml
from alarmes import ALARMES, NOME_SEVERIDADE, PRAZO, RUNBOOK, ancora, descricao

T = "Telemetria tres fusos"
NS = uuid.UUID("6f1c2a5e-0b7d-4c1e-9a3b-2d8e5f7a9c10")
u = lambda s: uuid.UUID(bytes=uuid.uuid5(NS, s).bytes, version=4).hex
JS = (Path(__file__).parent / "decodificar_float.js").read_text()
SITES = {"sao-paulo": "São Paulo", "irlanda": "Irlanda", "mexico": "México"}
K_MODBUS = "modbus.get[tcp://{$CLP.SP.ENDERECO},1,3,0,2,uint16]"
K_MQTT = 'mqtt.get["tcp://{$BROKER.IE}","irlanda/sorter01/telemetria"]'


def jp(caminho):
    return [{"type": "JSONPATH", "parameters": [caminho]}]


def etq(componente, site=None):
    """Etiquetas do item: a parte da cadeia que ele mede e, se for de um site só, qual."""
    return [{"tag": "component", "value": componente}] + ([{"tag": "site", "value": site}] if site else [])


def dep(chave, nome, caminho, tags, tipo="FLOAT", unidade="", mestre="tres_fusos.sonda", extra=None, triggers=None, mapa=None):
    it = {"uuid": u(chave), "name": nome, "type": "DEPENDENT", "key": chave, "delay": "0", "value_type": tipo,
          "preprocessing": extra or jp(caminho), "master_item": {"key": mestre}, "tags": tags}
    if unidade: it["units"] = unidade
    if mapa: it["valuemap"] = {"name": mapa}
    if triggers: it["triggers"] = triggers
    return it


def trig(nome, expr, alarme, deps=None, valor=None):
    _, sev, escopo, *_ = ALARMES[alarme]
    t = {"uuid": u(nome), "expression": expr, "name": nome, "priority": sev, "description": descricao(alarme), "manual_close": "YES",
         "url_name": "O que fazer", "url": f"{RUNBOOK}#{ancora(alarme)}", "tags": [{"tag": "scope", "value": escopo}]}
    if valor: t["opdata"] = valor
    if deps: t["dependencies"] = [{"name": d, "expression": e} for d, e in deps]
    return t


LINK_NOME = "Irlanda, link da borda fora do ar"
FTP_NOME = "México, nenhum arquivo novo há mais de {$FTP.IDADE.MAX} s"
FTP_EXPR = f"last(/{T}/tres_fusos.mx.ftp_idade)>{{$FTP.IDADE.MAX}}"
LINK_EXPR = f"max(/{T}/tres_fusos.ie.link,1m)=0"
CLP_NOME, CLP_EXPR = "São Paulo, CLP sem resposta por Modbus", f"nodata(/{T}/{K_MODBUS},2m)=1"
BROKER_NOME, BROKER_EXPR = "Irlanda, nenhuma mensagem no broker há 2 min", f"nodata(/{T}/{K_MQTT},2m)=1"
# dado atrasado é sintoma: cada causa conhecida abre antes e segura o aviso
CAUSAS = {"sao-paulo": [(CLP_NOME, CLP_EXPR)], "irlanda": [(LINK_NOME, LINK_EXPR), (BROKER_NOME, BROKER_EXPR)], "mexico": [(FTP_NOME, FTP_EXPR)]}
itens = [
    {"uuid": u("sonda"), "name": "Sonda de saúde da telemetria", "type": "HTTP_AGENT", "key": "tres_fusos.sonda",
     "delay": "30s", "history": "1d", "value_type": "TEXT", "trends": "0", "url": "{$SONDA.URL}", "timeout": "5s", "tags": etq("sonda"),
     "description": "Resposta em JSON de /saude. Os itens dependentes saem dela, numa leitura só.",
     "triggers": [trig("Sonda de saúde sem resposta", f"nodata(/{T}/tres_fusos.sonda,3m)=1", "sonda", valor="Sem leitura")]},
]
for site, nome in SITES.items():
    itens.append(dep(f"tres_fusos.atraso[{site}]", f"{nome}, atraso do último dado", f"$.sites['{site}'].atraso_s", etq("gateway", site), unidade="s",
                     triggers=[trig(f"{nome}, dado atrasado há mais de {{$ATRASO.MAX}} s", f"min(/{T}/tres_fusos.atraso[{site}],2m)>{{$ATRASO.MAX}}",
                                    "atraso", CAUSAS[site], "Atraso: {ITEM.LASTVALUE1}")]))
for site, nome in SITES.items():
    itens.append(dep(f"tres_fusos.congelado[{site}]", f"{nome}, dado congelado (1 congelado, 0 normal)", f"$.sites['{site}'].congelado",
                     etq("gateway", site), tipo="UNSIGNED", mapa="Dado congelado",
                     triggers=[trig(f"{nome}, dado congelado, chega com hora nova mas o valor não muda",
                                    f"last(/{T}/tres_fusos.congelado[{site}])=1", "congelado")]))
itens += [
    dep("tres_fusos.ie.link", "Irlanda, link da borda (1 ok, 0 fora)", "$.irlanda.link_ok", etq("borda", "irlanda"), tipo="UNSIGNED", mapa="Link",
        triggers=[trig(LINK_NOME, LINK_EXPR, "link")]),
    dep("tres_fusos.ie.fila", "Irlanda, mensagens guardadas na borda", "$.irlanda.fila", etq("borda", "irlanda"), tipo="UNSIGNED",
        triggers=[trig("Irlanda, fila da borda acima de {$FILA.MAX}", f"last(/{T}/tres_fusos.ie.fila)>{{$FILA.MAX}}", "fila",
                       valor="Na fila: {ITEM.LASTVALUE1}")]),
    dep("tres_fusos.mx.ftp_idade", "México, idade do último arquivo CSV", "$.mexico.ftp_idade_s", etq("ftp", "mexico"), unidade="s",
        triggers=[trig(FTP_NOME, FTP_EXPR, "ftp", valor="Último arquivo há {ITEM.LASTVALUE1}")]),
    dep("tres_fusos.sp.vel_gateway", "São Paulo, velocidade gravada pelo gateway", "$.sao_paulo.velocidade_gateway", etq("gateway", "sao-paulo"), unidade="m/s"),
    dep("tres_fusos.sp.parada_sem_carimbo", "São Paulo, parada sem carimbo do CLP (1 sem carimbo, 0 normal)", "$.sao_paulo.parada_sem_carimbo",
        etq("clp", "sao-paulo"), tipo="UNSIGNED", mapa="Carimbo da parada",
        triggers=[trig("São Paulo, sorter parado sem o CLP carimbar a parada", f"last(/{T}/tres_fusos.sp.parada_sem_carimbo)=1", "sem_carimbo")]),
    {"uuid": u("modbus"), "name": "São Paulo, registradores 0 e 1 do CLP (Modbus direto)", "type": "ZABBIX_ACTIVE",
     "key": K_MODBUS, "delay": "30s", "history": "1d", "value_type": "TEXT", "trends": "0", "tags": etq("clp", "sao-paulo"),
     "description": "Leitura independente do gateway: o agent 2 fala com o CLP sem passar por ele.",
     "triggers": [trig(CLP_NOME, CLP_EXPR, "clp", valor="Sem leitura")]},
    dep("tres_fusos.sp.vel_clp", "São Paulo, velocidade lida direto no CLP", None, etq("clp", "sao-paulo"), unidade="m/s", mestre=K_MODBUS,
        extra=[{"type": "JAVASCRIPT", "parameters": [JS]}]),
    {"uuid": u("mqtt"), "name": "Irlanda, mensagens do sorter no broker (MQTT)", "type": "ZABBIX_ACTIVE",
     "key": K_MQTT, "delay": "1m", "history": "1d", "value_type": "TEXT", "trends": "0", "tags": etq("broker", "irlanda"),
     "triggers": [trig(BROKER_NOME, BROKER_EXPR, "broker", [(LINK_NOME, LINK_EXPR)], "Sem leitura")]},
    dep("tres_fusos.ie.seq", "Irlanda, número de sequência da última mensagem", "$.seq", etq("broker", "irlanda"), tipo="UNSIGNED", mestre=K_MQTT),
]
# Os dois itens são lidos em segundos diferentes. Com a média de 5 min, uma parada normal do sorter bastava para uma leitura
# sair 2 m/s e a outra 0, e o alarme tocava à toa. Aqui as duas faixas de valores têm que ficar separadas a janela inteira.
gatilhos = [trig("São Paulo, gateway e CLP discordam da velocidade",
                 f"min(/{T}/tres_fusos.sp.vel_clp,5m)-max(/{T}/tres_fusos.sp.vel_gateway,5m)>{{$DIVERGENCIA.MAX}}"
                 f" or min(/{T}/tres_fusos.sp.vel_gateway,5m)-max(/{T}/tres_fusos.sp.vel_clp,5m)>{{$DIVERGENCIA.MAX}}",
                 "divergencia", valor="CLP {ITEM.LASTVALUE1}, gateway {ITEM.LASTVALUE2}")]
macros = [("{$SONDA.URL}", "http://sonda:8088/saude", "Endpoint da sonda de saúde"),
          ("{$CLP.SP.ENDERECO}", "simulador:5020", "CLP de São Paulo, host:porta Modbus TCP"),
          ("{$BROKER.IE}", "simulador:1883", "Broker MQTT da Irlanda, host:porta"),
          ("{$ATRASO.MAX}", "180", "Atraso máximo do dado, em segundos"),
          ("{$FILA.MAX}", "100", "Mensagens guardadas na borda antes de alarmar"),
          # menor que o tempo que o "dado atrasado" leva para abrir (ATRASO.MAX mais 2 min), senão o sintoma avisa antes da causa
          ("{$FTP.IDADE.MAX}", "180", "Idade máxima do último arquivo do México, em segundos"),
          ("{$DIVERGENCIA.MAX}", "0.1", "Diferença máxima de velocidade entre CLP e gateway, em m/s")]
mapas = {"Dado congelado": {"0": "Normal", "1": "Congelado"}, "Carimbo da parada": {"0": "Normal", "1": "Sem carimbo"}, "Link": {"0": "Fora", "1": "No ar"}}


def quadro(x, y, larg, alt, tipo, nome, campos):
    return {"type": tipo, "name": nome, "x": str(x), "y": str(y), "width": str(larg), "height": str(alt),
            "fields": [{"type": t, "name": n, "value": v} for t, n, v in campos]}


def valor(x, y, chave, nome):
    return quadro(x, y, 24, 2, "item", nome, [("ITEM", "itemid.0", {"host": T, "key": chave}), ("INTEGER", "show.0", "2"), ("INTEGER", "decimal_places", "0")])


def grafico(x, y, nome, ref):
    return quadro(x, y, 36, 6, "graph", nome, [("GRAPH", "graphid.0", {"host": T, "name": nome}), ("STRING", "reference", ref)])


CORES = ("5794F2", "B877D9", "56A64B")
graficos = [("Atraso do último dado por site", [f"tres_fusos.atraso[{s}]" for s in SITES]),
            ("São Paulo, velocidade no CLP e no gateway", ["tres_fusos.sp.vel_clp", "tres_fusos.sp.vel_gateway"])]
painel = {"uuid": u("painel"), "name": "Saúde da telemetria", "pages": [{"widgets":
          [valor(i * 24, 0, f"tres_fusos.congelado[{s}]", f"{n}, dado congelado") for i, (s, n) in enumerate(SITES.items())]
          + [valor(i * 24, 2, f"tres_fusos.atraso[{s}]", f"{n}, atraso") for i, (s, n) in enumerate(SITES.items())]
          + [grafico(i * 36, 4, nome, ref) for i, ((nome, _), ref) in enumerate(zip(graficos, ("AAAAA", "AAAAB")))]}]}
DESCRICAO = "Projeto didático. Vigia a camada que traz os dados dos três sites: sonda, CLP por Modbus, broker MQTT, borda e FTP."
doc = {"zabbix_export": {
    "version": "7.0",
    "template_groups": [{"uuid": u("grupo"), "name": "Templates/OT"}],
    "templates": [{"uuid": u("template"), "template": T, "name": T, "description": DESCRICAO,
                   "vendor": {"name": "Amanda Freire", "version": "7.0-1"},
                   "groups": [{"name": "Templates/OT"}], "items": itens,
                   "tags": [{"tag": "class", "value": "ot"}, {"tag": "target", "value": "telemetria-tres-fusos"}],
                   "macros": [{"macro": m, "value": v, "description": d} for m, v, d in macros],
                   "dashboards": [painel],
                   "valuemaps": [{"uuid": u("mapa " + n), "name": n, "mappings": [{"value": v, "newvalue": x} for v, x in m.items()]}
                                 for n, m in mapas.items()]}],
    "graphs": [{"uuid": u("grafico " + nome), "name": nome,
                "graph_items": [{"sortorder": str(i), "color": CORES[i], "item": {"host": T, "key": k}} for i, k in enumerate(chaves)]}
               for nome, chaves in graficos],
    "triggers": gatilhos}}
AQUI = Path(__file__).parent
out = AQUI / "template_telemetria_tres_fusos.yaml"
out.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=200))

# Documentação: as tabelas saem dos mesmos dados do template, então não envelhecem
TIPOS = {"HTTP_AGENT": "HTTP agent", "DEPENDENT": "Dependente", "ZABBIX_ACTIVE": "Agent 2, checagem ativa"}
todos = [(t, i["name"]) for i in itens for t in i.get("triggers", [])] + [(t, "") for t in gatilhos]


def tabela(cabecalho, linhas):
    cel = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(map(cel, l)) + " |" for l in [cabecalho, ["---"] * len(cabecalho), *linhas]])


def preencher(arq, blocos):
    """Troca o que está entre <!-- nome --> e <!-- fim --> pela tabela gerada."""
    texto = arq.read_text()
    for nome, novo in blocos.items():
        antes, resto = texto.split(f"<!-- {nome} -->", 1)
        texto = f"{antes}<!-- {nome} -->\n{novo}\n<!-- fim -->{resto.split('<!-- fim -->', 1)[1]}"
    arq.write_text(texto)


preencher(AQUI / "README.md", {
    "macros": tabela(["Macro", "Descrição", "Padrão"], [(f"`{m}`", d, f"`{v}`") for m, v, d in macros]),
    "itens": tabela(["Item", "Tipo", "Chave"], [(i["name"], TIPOS[i["type"]], f"`{i['key']}`") for i in itens]),
    "gatilhos": tabela(["Gatilho", "Severidade", "Expressão", "Fica quieto se já abriu"],
                       [(t["name"], NOME_SEVERIDADE[t["priority"]], f"`{t['expression']}`", "; ".join(d["name"] for d in t.get("dependencies", [])) or "-")
                        for t, _ in todos])})
fichas = "\n\n".join(f"### {tit}\n\n{tabela(['Severidade', 'Prazo para agir'], [(NOME_SEVERIDADE[sev], PRAZO[sev])])}\n\n"
                     f"- **O que significa:** {sig}\n- **Causa provável:** {causa}\n- **O que fazer:** {acao}"
                     for tit, sev, _, sig, causa, acao in ALARMES.values())
conta = {s: sum(t["priority"] == s for t, _ in todos) for s in PRAZO}
preencher(AQUI.parent / "ALARMES.md", {
    "distribuicao": tabela(["Severidade", "Gatilhos", "Parte do total"],
                           [(NOME_SEVERIDADE[s], n, f"{100 * n / len(todos):.0f} %") for s, n in conta.items()]),
    "fichas": fichas})
print(out, len(itens), "itens", len(todos), "gatilhos")
