"""Envio para a AWS e alarme de site sem dado, sem conta na AWS: PostgreSQL de verdade, DynamoDB e SNS simulados pelo moto."""
import importlib.util, json, os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import pytest

RAIZ = Path(__file__).parent.parent
DSN = os.environ.get("PG_DSN")
com_banco = pytest.mark.skipif(not DSN, reason="sem PG_DSN")
AGORA = datetime(2026, 12, 20, 12, 10, 30, tzinfo=timezone.utc)
pytest.importorskip("moto"); pytest.importorskip("paho.mqtt.client")


def modulo(nome):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "nuvem" / f"{nome}.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


@pytest.fixture
def con():
    import psycopg
    from telemetria import nuvem
    with psycopg.connect(DSN) as c:                            # tabela temporária: não encosta no que já está carregado
        c.execute((RAIZ / "sql" / "schema.sql").read_text().replace("CREATE TABLE IF NOT EXISTS", "CREATE TEMP TABLE")
                  .split("CREATE INDEX")[0])
        c.execute(nuvem.TABELA.replace("CREATE TABLE", "CREATE TEMP TABLE"))
        yield c


def amostrar(c, site, inicio, segundos, parado=(), qualidade="GOOD"):
    for i, s in enumerate(range(0, segundos, 5)):
        t = inicio + timedelta(seconds=s)
        for sinal, v in (("velocidade", 2.0), ("caixas_total", 100 + i), ("estado", 0 if s in parado else 1)):
            c.execute("INSERT INTO telemetria VALUES (%s,%s,%s,%s,%s,'u',%s,'teste')", (f"{site}/{sinal}", site, sinal, t, v, qualidade))


@com_banco
def test_minuto_so_sai_depois_de_fechado(con):
    from telemetria.nuvem import enviar
    ini = AGORA.replace(minute=8, second=0)
    amostrar(con, "irlanda", ini, 125, parado=range(60, 80, 5))        # 12:08, 12:09 e uma amostra de 12:10
    saiu = []
    assert enviar(con, lambda t, b: saiu.append((t, json.loads(b))), AGORA, 0) == 2
    assert [t for t, _ in saiu] == ["tres-fusos/irlanda/minuto"] * 2
    assert saiu[0][1] == {"ts_utc": "2026-12-20T12:08:00Z", "velocidade_ms": 2.0, "caixas_total": 111, "estado": 1,
                          "parado_s": 0, "qualidade": "GOOD", "amostras": 12}
    assert saiu[1][1]["parado_s"] == 20 and saiu[1][1]["estado"] == 1   # parada curta não some no resumo
    assert enviar(con, lambda t, b: saiu.append(t), AGORA, 0) == 0      # nada de novo, nada reenviado


@com_banco
def test_sem_internet_a_fila_fica_e_sai_na_volta(con):
    from telemetria.nuvem import enviar
    amostrar(con, "sao-paulo", AGORA.replace(minute=5, second=0), 305)
    saiu = []

    def cai_na_terceira(t, b):
        if len(saiu) == 2:
            raise ConnectionError("sem internet")
        saiu.append(json.loads(b)["ts_utc"][14:16])
    with pytest.raises(ConnectionError):
        enviar(con, cai_na_terceira, AGORA, 0)
    enviar(con, lambda t, b: saiu.append(json.loads(b)["ts_utc"][14:16]), AGORA, 0)
    assert saiu == ["05", "06", "07", "08", "09"]


@com_banco
def test_fila_antiga_sai_inteira_e_o_cenario_de_2027_fica_de_fora(con):
    from telemetria.nuvem import enviar, pendentes
    ini = AGORA - timedelta(hours=3)
    con.execute("INSERT INTO nuvem_enviado VALUES ('mexico', %s)", (ini.replace(second=0) - timedelta(minutes=1),))
    amostrar(con, "mexico", ini.replace(second=0), 3 * 3600)
    amostrar(con, "irlanda", datetime(2027, 10, 31, 1, 0, tzinfo=timezone.utc), 600)
    p = pendentes(con, AGORA)
    assert {s for s, *_ in p} == {"mexico"} and len(p) == 179           # o último minuto ainda está aberto
    assert all(len(b) < 1024 for *_, b in p)                            # 1 KB: uma unidade de escrita no DynamoDB


@pytest.fixture
def nuvem_falsa(monkeypatch):
    import boto3
    from moto import mock_aws
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(k, "teste")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    with mock_aws():
        t = boto3.resource("dynamodb").create_table(
            TableName="tres-fusos-minuto", BillingMode="PROVISIONED", ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 10},
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("site", "ts_utc")],
            KeySchema=[{"AttributeName": "site", "KeyType": "HASH"}, {"AttributeName": "ts_utc", "KeyType": "RANGE"}])
        yield t


def guardar(tabela, site, t, **x):
    tabela.put_item(Item={"site": site, "ts_utc": t.strftime("%Y-%m-%dT%H:%M:00Z"), "velocidade_ms": Decimal("2"), **x})


def test_alarme_avisa_uma_vez_na_abertura_e_uma_no_fim(nuvem_falsa):
    a, avisos = modulo("alarme"), []
    rodar = lambda t: a.verificar(nuvem_falsa, lambda s, c: avisos.append(s), t)
    for s in a.SITES:
        guardar(nuvem_falsa, s, AGORA)
    assert set(rodar(AGORA + timedelta(minutes=2)).values()) == {"NORMAL"} and avisos == []
    for m in range(3, 13):                                             # a Irlanda para em 12:10, os outros seguem
        for s in ("sao-paulo", "mexico"):
            guardar(nuvem_falsa, s, AGORA + timedelta(minutes=m))
        rodar(AGORA + timedelta(minutes=m))
    assert avisos == ["Irlanda parou de mandar dado"]
    guardar(nuvem_falsa, "irlanda", AGORA + timedelta(minutes=2))      # fila antiga chegando não prova que voltou
    assert rodar(AGORA + timedelta(minutes=12))["irlanda"] == "ABERTO"
    guardar(nuvem_falsa, "irlanda", AGORA + timedelta(minutes=12))
    rodar(AGORA + timedelta(minutes=13))
    assert avisos == ["Irlanda parou de mandar dado", "Irlanda voltou a mandar dado"]


def test_alarme_nao_se_engana_com_hora_no_futuro(nuvem_falsa):
    a, avisos = modulo("alarme"), []
    for s in a.SITES:
        guardar(nuvem_falsa, s, AGORA)
    guardar(nuvem_falsa, "sao-paulo", AGORA + timedelta(hours=5))      # relógio errado não pode calar o alarme
    a.verificar(nuvem_falsa, lambda s, c: avisos.append(s), AGORA + timedelta(minutes=10))
    assert "São Paulo parou de mandar dado" in avisos


def test_aviso_que_falha_e_tentado_de_novo(nuvem_falsa):
    a, avisos = modulo("alarme"), []

    def falha(s, c):
        raise RuntimeError("SNS fora")
    with pytest.raises(RuntimeError):
        a.verificar(nuvem_falsa, falha, AGORA)
    a.verificar(nuvem_falsa, lambda s, c: avisos.append(s), AGORA)
    assert len(avisos) == 3


def test_handler_publica_no_sns_com_assunto_ascii(nuvem_falsa, monkeypatch):
    import boto3
    from moto.core import DEFAULT_ACCOUNT_ID
    from moto.sns import sns_backends
    arn = boto3.client("sns").create_topic(Name="tres-fusos-avisos")["TopicArn"]
    monkeypatch.setenv("TABELA", "tres-fusos-minuto"); monkeypatch.setenv("AVISOS", arn)
    modulo("alarme").handler({}, None)
    msgs = sns_backends[DEFAULT_ACCOUNT_ID]["us-east-2"].topics[arn].sent_notifications
    assert len(msgs) == 3
    for m in msgs:
        assert m[2].isascii() and len(m[2]) < 100
    assert any("México" in m[1] for m in msgs)


def test_modelo_igual_ao_gerador_e_nomes_casados():
    import yaml
    from telemetria import nuvem
    texto = (RAIZ / "nuvem" / "modelo.yaml").read_text()
    assert texto == modulo("gerar_modelo").gerar()

    class L(yaml.SafeLoader): pass
    L.add_multi_constructor("!", lambda l, suf, no: l.construct_scalar(no) if isinstance(no, yaml.ScalarNode) else l.construct_sequence(no))
    r = yaml.load(texto, L)["Resources"]
    regra = r["Regra"]["Properties"]
    assert nuvem.PREFIXO == f"$aws/rules/{regra['RuleName']}/"
    assert "'tres-fusos/+/minuto'" in regra["TopicRulePayload"]["Sql"]
    assert r["Alarme"]["Properties"]["Code"]["ZipFile"].rstrip() == (RAIZ / "nuvem" / "alarme.py").read_text().rstrip()
    cap = r["Tabela"]["Properties"]["ProvisionedThroughput"]
    assert cap["ReadCapacityUnits"] <= 25 and cap["WriteCapacityUnits"] <= 25      # a cota gratuita do DynamoDB
    assert 1 / nuvem.PAUSA_S <= cap["WriteCapacityUnits"]                          # esvaziar a fila não estoura a tabela
