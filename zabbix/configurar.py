"""Importa o template no Zabbix e cria o host que o agent 2 vai alimentar, pela API JSON-RPC (Zabbix 7.0).

    python zabbix/configurar.py http://localhost:8081 Admin zabbix
"""
import json, sys, urllib.request
from pathlib import Path

AQUI = Path(__file__).parent
HOST = "sorter-tres-fusos"            # o mesmo nome que ZBX_HOSTNAME do agent 2 no docker-compose


class Api:
    def __init__(self, url, usuario, senha):
        self.url, self.token = url.rstrip("/") + "/api_jsonrpc.php", None
        self.token = self.chamar("user.login", {"username": usuario, "password": senha})

    def chamar(self, metodo, params):
        cab = {"Content-Type": "application/json-rpc"}
        if self.token:
            cab["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url, json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params, "id": 1}).encode(), cab)
        r = json.load(urllib.request.urlopen(req, timeout=90))
        if "error" in r:
            raise RuntimeError(f"{metodo}: {r['error']}")
        return r["result"]


def main(url, usuario, senha):
    api = Api(url, usuario, senha)
    regra = {"createMissing": True, "updateExisting": True}
    tudo = {**regra, "deleteMissing": True}              # o que saiu do template sai também do Zabbix
    api.chamar("configuration.import", {"format": "yaml", "source": (AQUI / "template_telemetria_tres_fusos.yaml").read_text(),
                                        "rules": {"template_groups": regra, "templates": regra, "valueMaps": tudo, "items": tudo,
                                                  "triggers": tudo, "graphs": tudo, "templateDashboards": tudo}})
    tpl = api.chamar("template.get", {"filter": {"host": "Telemetria tres fusos"}, "output": ["templateid"]})[0]["templateid"]
    grupos = api.chamar("hostgroup.get", {"filter": {"name": "Sorters"}, "output": ["groupid"]})
    gid = grupos[0]["groupid"] if grupos else api.chamar("hostgroup.create", {"name": "Sorters"})["groupids"][0]
    if not api.chamar("host.get", {"filter": {"host": HOST}, "output": ["hostid"]}):
        api.chamar("host.create", {"host": HOST, "groups": [{"groupid": gid}], "templates": [{"templateid": tpl}]})
    print("template importado e host", HOST, "pronto")


if __name__ == "__main__":
    main(*sys.argv[1:4])
