import json, struct
from datetime import datetime
from pathlib import Path
from telemetria.planta import Sorter
from telemetria.sites import sao_paulo as sp, irlanda as ie, mexico as mx
from telemetria.gateways import modbus_sp, mqtt_ie, csv_mx
from telemetria.relogio import CorrecaoDeRelogio
from telemetria.central import Historiador
from telemetria.aws import sitewise_entries
from telemetria.model import utc


def sorter(site, v=2.0, c=70000, e=1):
    s = Sorter(site); s.velocidade, s.caixas, s.estado = v, c, e
    return s


def test_float_com_palavras_invertidas_e_inteiro_de_32_bits():
    t = utc(2027, 1, 10, 12)
    regs = sp.registradores(sorter("sao-paulo", 1.234, 70000), t)
    alta, baixa = struct.unpack(">HH", struct.pack(">f", 1.234))
    assert regs[0:2] == [baixa, alta]                       # quem lê sem desinverter recebe lixo
    out = modbus_sp.decodificar(regs, t, CorrecaoDeRelogio(sp.TZ))
    v = {a.sinal: a.valor for a in out}
    assert abs(v["velocidade"] - 1.234) < 1e-4 and v["caixas_total"] == 70000


def test_pes_por_minuto_viram_metros_por_segundo():
    g = mqtt_ie.GatewayIrlanda()
    out = g.decodificar(ie.mensagem(1, sorter("irlanda", 1.8), utc(2027, 6, 1, 12)))
    assert abs([a for a in out if a.sinal == "velocidade"][0].valor - 1.8) < 1e-3
    # verão em Dublin, 13:00 local é 12:00 UTC
    assert out[0].ts_utc == utc(2027, 6, 1, 12)


def test_csv_do_mexico_le_dia_antes_do_mes(tmp_path: Path):
    arq = tmp_path / "x.csv"
    arq.write_text(mx.CABECALHO + "05/11/2027;08:00:00;estado;OPERANDO\n")
    a = csv_mx.ler(arq)[0]
    assert a.ts_utc == utc(2027, 11, 5, 14)                 # 5 de novembro, não 11 de maio
    assert a.qualidade == "UNCERTAIN"                       # CSV sem qualidade nunca vira GOOD
    errado = csv_mx.ler(arq, formato_data="%m/%d/%Y")[0]
    assert errado.ts_utc.month == 5                         # o mesmo arquivo lido do jeito errado


def test_historiador_ordena_pela_origem_e_descarta_duplicata():
    h = Historiador()
    from telemetria.model import Amostra
    a1 = Amostra("mexico", "estado", 1, utc(2027, 1, 1, 0, 1))
    a0 = Amostra("mexico", "estado", 1, utc(2027, 1, 1, 0, 0))
    assert h.gravar(a1) and h.gravar(a0) and not h.gravar(a0)
    assert [a.ts_utc for a in h.serie(a0.tag)] == [a0.ts_utc, a1.ts_utc]
    assert h.fora_de_ordem == 1 and h.duplicadas == 1


def test_guarda_e_reenvia_nao_perde_nem_embaralha():
    b, saida = mqtt_ie.GuardaEReenvia(), []
    for i in range(5):
        b.enviar(i, link_ok=False, publicar=saida.append)
    b.enviar(5, link_ok=True, publicar=saida.append)
    assert saida == [0, 1, 2, 3, 4, 5]


def test_corpo_do_sitewise():
    from telemetria.model import Amostra
    e = sitewise_entries([Amostra("irlanda", "velocidade", 1.8, utc(2027, 10, 31, 1, 30, 0))])[0]
    assert e["propertyAlias"] == "/irlanda/sorter01/velocidade"
    assert e["propertyValues"][0]["timestamp"] == {"timeInSeconds": 1824946200, "offsetInNanos": 0}
    assert e["propertyValues"][0]["quality"] == "GOOD"


def test_lotes_de_10_e_deslocamento_para_agora():
    from telemetria.aws import lotes, deslocar_para_agora
    from telemetria.model import Amostra
    a = [Amostra("mexico", "estado", 1, utc(2027, 10, 31, 1, 0, i)) for i in range(25)]
    assert [len(l) for l in lotes(list(range(25)))] == [10, 10, 5]
    d = deslocar_para_agora(a, utc(2027, 1, 1, 12))
    assert d[-1].ts_utc == utc(2027, 1, 1, 12) and (d[1].ts_utc - d[0].ts_utc).total_seconds() == 1
