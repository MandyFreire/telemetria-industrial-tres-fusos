import json, re, struct, subprocess, shutil
from pathlib import Path
import pytest, yaml

Z = Path(__file__).parent.parent / "zabbix"
DOC = yaml.safe_load((Z / "template_telemetria_tres_fusos.yaml").read_text())["zabbix_export"]
TPL = DOC["templates"][0]
ITENS = {i["key"]: i for i in TPL["items"]}


def todos_os_gatilhos():
    for i in TPL["items"]:
        yield from i.get("triggers", [])
    yield from DOC.get("triggers", [])


def test_uuids_unicos_e_validos():
    uuids = [TPL["uuid"], DOC["template_groups"][0]["uuid"]] + [i["uuid"] for i in TPL["items"]] + [t["uuid"] for t in todos_os_gatilhos()] \
        + [x["uuid"] for x in TPL["valuemaps"] + TPL["dashboards"] + DOC["graphs"]]
    assert len(uuids) == len(set(uuids)) and all(re.fullmatch(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", x) for x in uuids)   # o Zabbix só aceita UUIDv4


def test_gatilhos_apontam_para_itens_que_existem():
    for t in todos_os_gatilhos():
        for chave in re.findall(r"/Telemetria tres fusos/(.+?),[0-9]+m\)|/Telemetria tres fusos/([^)]+)\)", t["expression"]):
            k = chave[0] or chave[1]
            assert k in ITENS, (t["name"], k)


def test_dependentes_tem_mestre_que_existe():
    for i in TPL["items"]:
        if i["type"] == "DEPENDENT":
            assert i["master_item"]["key"] in ITENS


def test_congelado_tem_item_e_gatilho_por_site():
    for site in ("sao-paulo", "irlanda", "mexico"):
        i = ITENS[f"tres_fusos.congelado[{site}]"]
        assert i["preprocessing"][0]["parameters"] == [f"$.sites['{site}'].congelado"]      # o mesmo campo que a sonda responde
        assert i["triggers"][0]["expression"] == f"last(/Telemetria tres fusos/tres_fusos.congelado[{site}])=1"


def test_divergencia_so_acusa_se_as_faixas_ficam_separadas_a_janela_inteira():
    """A média de 5 min acusava à toa numa parada normal, visto num Zabbix 7.0 real em 28/12/2026."""
    e = next(t["expression"] for t in DOC["triggers"] if "discordam" in t["name"])
    clp, gw = "/Telemetria tres fusos/tres_fusos.sp.vel_clp,5m", "/Telemetria tres fusos/tres_fusos.sp.vel_gateway,5m"
    assert e == f"min({clp})-max({gw})>{{$DIVERGENCIA.MAX}} or min({gw})-max({clp})>{{$DIVERGENCIA.MAX}}"


def test_macros_usadas_estao_definidas():
    texto = (Z / "template_telemetria_tres_fusos.yaml").read_text()
    definidas = {m["macro"] for m in TPL["macros"]}
    assert set(re.findall(r"\{\$[A-Z.]+\}", texto)) <= definidas


@pytest.mark.skipif(not shutil.which("node"), reason="sem node")
def test_javascript_do_zabbix_desinverte_as_palavras_como_o_gateway():
    from telemetria.sites import sao_paulo as sp
    js = (Z / "decodificar_float.js").read_text()
    for x in (2.0, 1.8, 0.0, 2.2):
        regs = sp.float_palavras_invertidas(x)             # o que o CLP grava nos registradores 0 e 1
        prog = f"var value={json.dumps(json.dumps(regs))}; function f(){{ {js} }} console.log(f());"
        assert abs(float(subprocess.check_output(["node", "-e", prog])) - struct.unpack(">f", struct.pack(">f", x))[0]) < 1e-9


def test_a_causa_avisa_antes_do_sintoma_no_mexico():
    """O gatilho de dado atrasado abre em ATRASO.MAX mais 2 min. O de arquivo tem que abrir antes, senão a dependência não segura nada."""
    m = {x["macro"]: x["value"] for x in TPL["macros"]}
    assert int(m["{$FTP.IDADE.MAX}"]) < int(m["{$ATRASO.MAX}"]) + 120


def test_a_severidade_segue_a_regra_e_poucos_alarmes_sao_altos():
    from collections import Counter
    n = Counter(t["priority"] for t in todos_os_gatilhos())
    assert n["HIGH"] == 1 and n["HIGH"] < n["AVERAGE"] < n["WARNING"]


def test_todo_gatilho_diz_o_que_fazer_e_a_ficha_existe():
    fichas = {l[4:].strip().lower().replace(" ", "-") for l in (Z.parent / "ALARMES.md").read_text().splitlines() if l.startswith("### ")}
    for t in todos_os_gatilhos():
        assert all(x in t["description"] for x in ("Causa provável:", "O que fazer:", "Prazo:")), t["name"]
        assert t["url"].split("#")[1] in fichas, t["name"]


def test_dado_atrasado_e_sintoma_e_tem_causa_que_segura_em_todos_os_sites():
    nomes = {t["name"]: t["expression"] for t in todos_os_gatilhos()}
    for site in ("sao-paulo", "irlanda", "mexico"):
        deps = ITENS[f"tres_fusos.atraso[{site}]"]["triggers"][0]["dependencies"]
        assert deps and all(nomes[d["name"]] == d["expression"] for d in deps)      # o Zabbix liga pelo par nome e expressão


def test_mapas_graficos_e_painel_apontam_para_o_que_existe():
    mapas = {m["name"] for m in TPL["valuemaps"]}
    assert {i["valuemap"]["name"] for i in TPL["items"] if "valuemap" in i} == mapas
    graficos = {g["name"] for g in DOC["graphs"]}
    assert all(gi["item"]["key"] in ITENS for g in DOC["graphs"] for gi in g["graph_items"])
    for w in TPL["dashboards"][0]["pages"][0]["widgets"]:
        for f in w["fields"]:
            assert f["type"] != "ITEM" or f["value"]["key"] in ITENS
            assert f["type"] != "GRAPH" or f["value"]["name"] in graficos


def test_parada_sem_carimbo_le_o_campo_que_a_sonda_responde():
    i = ITENS["tres_fusos.sp.parada_sem_carimbo"]
    assert i["preprocessing"][0]["parameters"] == ["$.sao_paulo.parada_sem_carimbo"]
    assert i["triggers"][0]["priority"] == "AVERAGE" and i["triggers"][0]["expression"].endswith("=1")
