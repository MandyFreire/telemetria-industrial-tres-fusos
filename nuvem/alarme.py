"""Lambda do alarme "site parou de mandar dado". Roda a cada minuto e avisa por e-mail na abertura e no encerramento.

Mede a idade da hora de ORIGEM do último minuto, não a hora de chegada: uma fila antiga sendo despejada não fecha o alarme.
"""
import os
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.conditions import Key

SITES = {"sao-paulo": "São Paulo", "irlanda": "Irlanda", "mexico": "México"}
LIMITE_S = int(os.environ.get("LIMITE_S", 300))
FOLGA_S = 120                                    # hora no futuro além disto é relógio errado e não prova que o site está vivo


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def idade(tabela, site, agora):
    r = tabela.query(KeyConditionExpression=Key("site").eq(site) & Key("ts_utc").lte(iso(agora + timedelta(seconds=FOLGA_S))),
                     ScanIndexForward=False, Limit=1)["Items"]
    if not r:
        return None, None
    ultimo = r[0]["ts_utc"]
    # ts_utc é o começo do minuto; o dado vai até 60 s depois
    fim = datetime.strptime(ultimo, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(seconds=60)
    return (agora - fim).total_seconds(), ultimo


def verificar(tabela, avisar, agora):
    saida = {}
    for site, nome in SITES.items():
        chave = {"site": "alarme#" + site, "ts_utc": "estado"}
        antes = tabela.get_item(Key=chave).get("Item", {})
        seg, ultimo = idade(tabela, site, agora)
        aberto = seg is None or seg > LIMITE_S
        saida[site] = "ABERTO" if aberto else "NORMAL"
        if aberto == antes.get("aberto", False):
            continue
        if aberto:
            quando = f"Último dado: {ultimo} (UTC), há {int(seg // 60)} min." if ultimo else "Nenhum dado recebido até agora."
            avisar(f"{nome} parou de mandar dado", f"{quando}\nA conexão pode estar verde mesmo assim. Confira o gateway, o link e o envio para a nuvem.")
        else:
            avisar(f"{nome} voltou a mandar dado", f"Último dado: {ultimo} (UTC).\nSem dado desde {antes.get('desde', '?')} (UTC).")
        # grava depois de avisar: se o aviso falhar, a próxima execução tenta de novo
        tabela.put_item(Item={**chave, "aberto": aberto, "desde": (ultimo or iso(agora)) if aberto else iso(agora)})
    return saida


def handler(evento, contexto):
    tabela = boto3.resource("dynamodb").Table(os.environ["TABELA"])
    sns = boto3.client("sns")
    # o assunto do SNS só aceita ASCII; o nome com acento vai no corpo
    def avisar(assunto, corpo):
        ascii_ = assunto.translate(str.maketrans("ãéç", "aec"))
        sns.publish(TopicArn=os.environ["AVISOS"], Subject=ascii_, Message=f"{assunto}\n\n{corpo}")
    return verificar(tabela, avisar, datetime.now(timezone.utc))
