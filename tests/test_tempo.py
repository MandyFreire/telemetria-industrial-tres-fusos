from datetime import datetime
import pytest
from telemetria.relogio import (existe, ambigua, local_para_utc, HoraInexistente,
                                ResolvedorDeHoraRepetida, CorrecaoDeRelogio)
from telemetria.model import utc, Amostra

DUB, SP, MX = "Europe/Dublin", "America/Sao_Paulo", "America/Mexico_City"


def test_entrada_do_horario_de_verao_cria_hora_que_nao_existe():
    # 28/03/2027, o relógio de Dublin pula de 01:00 para 02:00
    assert not existe(datetime(2027, 3, 28, 1, 30), DUB)
    with pytest.raises(HoraInexistente):
        local_para_utc(datetime(2027, 3, 28, 1, 30), DUB)


def test_saida_do_horario_de_verao_repete_uma_hora():
    # 31/10/2027, 01:30 acontece duas vezes em Dublin
    t = datetime(2027, 10, 31, 1, 30)
    assert ambigua(t, DUB)
    assert local_para_utc(t, DUB, 0) == utc(2027, 10, 31, 0, 30)
    assert local_para_utc(t, DUB, 1) == utc(2027, 10, 31, 1, 30)


def test_sao_paulo_e_mexico_nao_tem_horario_de_verao_em_2027():
    for tz in (SP, MX):
        for mes in (1, 3, 7, 10, 11):
            assert not ambigua(datetime(2027, mes, 15, 1, 30), tz)
            assert existe(datetime(2027, mes, 15, 1, 30), tz)


def test_resolvedor_acompanha_a_volta_do_relogio():
    r = ResolvedorDeHoraRepetida(DUB)
    r.resolver(1, datetime(2027, 10, 31, 0, 59))            # antes da hora repetida
    a, qa = r.resolver(2, datetime(2027, 10, 31, 1, 30))    # primeira passagem
    b, qb = r.resolver(3, datetime(2027, 10, 31, 1, 10))    # hora local voltou, segunda passagem
    assert (a, qa) == (utc(2027, 10, 31, 0, 30), "GOOD")
    assert (b, qb) == (utc(2027, 10, 31, 1, 10), "GOOD")


def test_resolvedor_sem_historico_marca_incerto():
    r = ResolvedorDeHoraRepetida(DUB)
    _, q = r.resolver(10, datetime(2027, 10, 31, 1, 30))
    assert q == "UNCERTAIN"


def test_correcao_do_relogio_do_clp():
    c = CorrecaoDeRelogio(SP)
    agora = utc(2027, 10, 31, 1, 0)
    c.medir(datetime(2027, 10, 30, 22, 7), agora)            # CLP mostra 7 min a mais
    assert c.corrigir(datetime(2027, 10, 30, 22, 37)) == utc(2027, 10, 31, 1, 30)


def test_amostra_recusa_hora_sem_fuso():
    with pytest.raises(ValueError):
        Amostra("mexico", "estado", 1, datetime(2027, 1, 1))
