"""Avisos por e-mail: nada sensível no repositório e, sem .env, nada sai da máquina."""
import re, sys
from pathlib import Path
import yaml

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "zabbix"))
import notificar


def test_env_fica_fora_do_git_e_o_exemplo_nao_tem_senha():
    assert ".env" in (RAIZ / ".gitignore").read_text().split()
    exemplo = notificar.ler_env(RAIZ / ".env.example")
    assert exemplo["SMTP_SENHA"] == "" and exemplo["SMTP_HOST"] == "mailpit"
    assert all(exemplo[k].endswith("@exemplo.invalid") for k in ("ALERTA_PLANTAO", "ALERTA_SUPERVISOR", "SMTP_DE"))


def test_variavel_de_ambiente_ganha_do_arquivo(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("# comentário\nLEMBRETE=30m\nSMTP_SENHA=a=b\n")
    monkeypatch.setenv("LEMBRETE", "5m")
    e = notificar.ler_env(tmp_path / ".env")
    assert e["LEMBRETE"] == "5m" and e["SMTP_SENHA"] == "a=b"


def test_regra_do_supervisor_aponta_para_painel_e_fonte_que_existem():
    import json
    regra = yaml.safe_load((RAIZ / "grafana/provisioning/alerting/avisos.yaml").read_text())["groups"][0]["rules"][0]
    painel = json.loads((RAIZ / "grafana/dashboards/supervisor-turno.json").read_text())
    alvo = {str(p["id"]): p["title"] for p in painel["panels"] if "title" in p}
    assert painel["uid"] == regra["annotations"]["__dashboardUid__"] and alvo[regra["annotations"]["__panelId__"]] == "Alarmes ativos"
    fonte = yaml.safe_load((RAIZ / "grafana/provisioning/datasources/postgres.yaml").read_text())["datasources"][0]["uid"]
    assert regra["data"][0]["datasourceUid"] == fonte
