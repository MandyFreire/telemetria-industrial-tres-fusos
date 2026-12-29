"""Liga os avisos por e-mail do Zabbix ao plantão. Rode depois de configurar.py. Pode rodar de novo: atualiza o que já existe.

    python zabbix/notificar.py http://localhost:8081 Admin zabbix

Lê servidor, destinatários e senha do arquivo .env (modelo em .env.example) ou das variáveis de ambiente.
Um e-mail quando o problema abre, um lembrete a cada LEMBRETE enquanto ninguém reconhece, um quando fecha.
"""
import os, secrets, sys
from pathlib import Path
from configurar import Api

SEGURANCA = {"nenhuma": 0, "starttls": 1, "tls": 2}
SEVERIDADES = ("Não classificada", "Informação", "Aviso", "Média", "Alta", "Desastre")
NOME = "E-mail do plantão"
AVISO_OU_PIOR = 0b111100                # bits de severidade: aviso, média, alta e desastre
PROBLEMA, FECHOU, ATUALIZOU = 0, 1, 2


def ler_env(arq=Path(__file__).parent.parent / ".env"):
    """O .env no formato CHAVE=valor. Variável de ambiente ganha do arquivo, como no docker compose."""
    linhas = arq.read_text().splitlines() if arq.exists() else []
    pares = (l.split("=", 1) for l in linhas if "=" in l and not l.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pares} | dict(os.environ)


def corpo(cor, titulo, linhas, painel):
    tr = "".join(f'<tr><td style="padding:4px 16px 4px 0;color:#666">{k}</td><td style="padding:4px 0">{v}</td></tr>' for k, v in linhas)
    return (f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#222;max-width:640px">'
            f'<div style="border-left:6px solid {cor};padding:4px 12px;font-size:17px;font-weight:bold">{titulo}</div>'
            f'<table style="margin:14px 0;border-collapse:collapse">{tr}</table>'
            f'<a href="{painel}">Abrir o painel do plantão</a>'
            f'<p style="color:#888;font-size:12px">Telemetria em três fusos, projeto didático. Horários em UTC.</p></div>')


def mensagens(grafana):
    painel = grafana.rstrip("/") + "/d/plantao"
    base = [("Severidade", "{EVENT.SEVERITY}"), ("Início", "{EVENT.DATE} {EVENT.TIME}")]
    return [
        {"eventsource": 0, "recovery": PROBLEMA, "subject": "[{EVENT.SEVERITY}] {EVENT.NAME}",
         "message": corpo("#c4162a", "{EVENT.NAME}", base + [("Aberto há", "{EVENT.AGE}"), ("Valor agora", "{EVENT.OPDATA}"),
                                                              ("Detalhes", "{TRIGGER.DESCRIPTION}"),
                                                              ("Passo a passo", '<a href="{TRIGGER.URL}">Abrir a ficha deste alarme</a>')], painel)},
        {"eventsource": 0, "recovery": FECHOU, "subject": "[Resolvido] {EVENT.NAME}",
         "message": corpo("#4b8b5a", "Resolvido: {EVENT.NAME}", base + [("Fim", "{EVENT.RECOVERY.DATE} {EVENT.RECOVERY.TIME}"),
                                                                        ("Durou", "{EVENT.DURATION}")], painel)},
        {"eventsource": 0, "recovery": ATUALIZOU, "subject": "[Atualizado] {EVENT.NAME}",
         "message": corpo("#e0a800", "{USER.FULLNAME} atualizou: {EVENT.NAME}", base + [("Mensagem", "{EVENT.UPDATE.MESSAGE}")], painel)},
    ]


def gravar(api, objeto, chave, id_, dados):
    """Cria, ou atualiza se já existe um com o mesmo nome."""
    achou = api.chamar(f"{objeto}.get", {"filter": {chave: dados[chave]}, "output": [id_]})
    if achou:
        api.chamar(f"{objeto}.update", {id_: achou[0][id_], **{k: v for k, v in dados.items() if k != "eventsource"}})
        return achou[0][id_]
    return api.chamar(f"{objeto}.create", dados)[id_ + "s"][0]


def main(url, usuario, senha):
    e, api = ler_env(), Api(url, usuario, senha)
    v = lambda k, padrao: e.get(k) or padrao
    para = [x.strip() for x in v("ALERTA_PLANTAO", "plantao@exemplo.invalid").split(";") if x.strip()]
    api.chamar("settings.update", {f"severity_name_{i}": n for i, n in enumerate(SEVERIDADES)})

    seg = SEGURANCA[v("SMTP_SEGURANCA", "nenhuma")]
    autentica = bool(e.get("SMTP_USUARIO"))
    midia = gravar(api, "mediatype", "name", "mediatypeid", {
        "name": NOME, "type": 0, "status": 0, "smtp_server": v("SMTP_HOST", "mailpit"), "smtp_port": int(v("SMTP_PORTA", "1025")),
        "smtp_email": v("SMTP_DE", "telemetria@exemplo.invalid"), "smtp_helo": v("SMTP_DE", "telemetria@exemplo.invalid").split("@")[-1],
        "smtp_security": seg, **({"smtp_verify_peer": 1, "smtp_verify_host": 1} if seg else {}),
        "smtp_authentication": int(autentica), **({"username": e["SMTP_USUARIO"], "passwd": e.get("SMTP_SENHA", "")} if autentica else {}),
        "message_format": 1, "message_templates": mensagens(v("GRAFANA_URL", "http://localhost:3000"))})

    # o plantão só enxerga os sorters e não entra na tela do Zabbix: é um destinatário, não um operador
    sorters = api.chamar("hostgroup.get", {"filter": {"name": "Sorters"}, "output": ["groupid"]})[0]["groupid"]
    grupo = gravar(api, "usergroup", "name", "usrgrpid", {"name": "Plantão OT", "gui_access": 3, "hostgroup_rights": [{"id": sorters, "permission": 2}]})
    papel = api.chamar("role.get", {"filter": {"name": "User role"}, "output": ["roleid"]})[0]["roleid"]
    destinatario = {"username": "plantao", "name": "Plantão", "roleid": papel, "usrgrps": [{"usrgrpid": grupo}],
                    "medias": [{"mediatypeid": midia, "sendto": para, "active": 0, "severity": AVISO_OU_PIOR, "period": "1-7,00:00-24:00"}]}
    if not api.chamar("user.get", {"filter": {"username": "plantao"}, "output": ["userid"]}):
        destinatario["passwd"] = secrets.token_urlsafe(24)
    gravar(api, "user", "username", "userid", destinatario)

    envio = {"operationtype": 0, "opmessage": {"default_msg": 1, "mediatypeid": midia}, "opmessage_grp": [{"usrgrpid": grupo}]}
    lembrete = v("LEMBRETE", "30m")
    abertura = mensagens(v("GRAFANA_URL", "http://localhost:3000"))[0]
    cobranca = {"default_msg": 0, "mediatypeid": midia, "subject": "[Lembrete] " + abertura["subject"], "message": abertura["message"]}
    gravar(api, "action", "name", "actionid", {
        "name": "Avisar o plantão", "eventsource": 0, "status": 0, "esc_period": lembrete,
        "filter": {"evaltype": 0, "conditions": [{"conditiontype": 0, "operator": 0, "value": sorters}]},      # só o grupo Sorters
        "operations": [{**envio, "esc_step_from": 1, "esc_step_to": 1, "esc_period": "0"},
                       {**envio, "opmessage": cobranca, "esc_step_from": 2, "esc_step_to": 0, "esc_period": "0", "evaltype": 0,
                        "opconditions": [{"conditiontype": 14, "operator": 0, "value": "0"}]}],               # enquanto ninguém reconhece
        "recovery_operations": [{"operationtype": 11, "opmessage": {"default_msg": 1}}],
        "update_operations": [{"operationtype": 12, "opmessage": {"default_msg": 1}}]})
    print(f"avisos ligados: {len(para)} destinatário(s), servidor {v('SMTP_HOST', 'mailpit')}, lembrete a cada {lembrete}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
