"""O painel do plantão só funciona se os nomes baterem com o template, com o grupo do host e com a fonte de dados."""
import json, re
from pathlib import Path
import yaml

RAIZ = Path(__file__).parent.parent
PAINEIS = json.loads((RAIZ / "grafana/dashboards/plantao.json").read_text())["panels"]
ALVOS = [a for p in PAINEIS for a in p["targets"]]


def test_filtros_de_item_acham_os_tres_sites_no_template():
    tpl = yaml.safe_load((RAIZ / "zabbix/template_telemetria_tres_fusos.yaml").read_text())["zabbix_export"]["templates"][0]
    filtros = [(a["item"]["filter"], p["transformations"][0]["options"]["regex"]) for p in PAINEIS for a in p["targets"] if "item" in a]
    assert len(filtros) == 2
    for item, renomear in filtros:
        nomes = [i["name"] for i in tpl["items"] if re.search(item.strip("/"), i["name"])]
        assert {re.fullmatch(renomear, n).group(1) for n in nomes} == {"São Paulo", "Irlanda", "México"} and len(nomes) == 3


def test_grupo_e_fonte_de_dados_existem():
    fonte = yaml.safe_load((RAIZ / "grafana/provisioning/datasources/zabbix.yaml").read_text())["datasources"][0]
    assert {a["group"]["filter"] for a in ALVOS} == {"Sorters"} and '"Sorters"' in (RAIZ / "zabbix/configurar.py").read_text()
    assert {(p["datasource"]["uid"], p["datasource"]["type"]) for p in PAINEIS} == {(fonte["uid"], fonte["type"])}
