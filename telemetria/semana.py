"""Passa a semana de operação pelo formato de cada site e pelos gateways, e devolve tudo normalizado em UTC.

Os transportes (Modbus TCP, MQTT, CSV) já foram exercitados no cenário de 2 h em cenario.py.
Aqui o foco é o conteúdo: cada site codifica do seu jeito e o gateway desfaz, minuto a minuto.
"""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .operacao import gerar, MINUTO, CAUSAS
from .relogio import CorrecaoDeRelogio, ResolvedorDeHoraRepetida, local_para_utc
from .sites import sao_paulo as sp, irlanda as ie, mexico as mx

CODIGO_SP = {c: i + 1 for i, c in enumerate(CAUSAS)}                       # o CLP guarda a causa como número
TEXTO_IE = dict(zip(CAUSAS, ["JAM", "LANE_FULL", "SCANNER_FAULT", "WMS_DOWN", "PLANNED"]))
TEXTO_MX = dict(zip(CAUSAS, ["ATASCO", "RAMPA_LLENA", "FALLA_LECTOR", "WMS_CAIDO", "PLANEADA"]))
DE_SP = {v: k for k, v in CODIGO_SP.items()}
DE_IE = {v: k for k, v in TEXTO_IE.items()}
DE_MX = {v: k for k, v in TEXTO_MX.items()}


def _paradas_por_minuto(sem, site):
    causa = {}
    for p in sem.paradas:
        if p.site == site:
            t = p.inicio
            while t < p.fim:
                causa[t] = p.causa
                t += MINUTO
    return causa


def _juntar(site, minutos_com_causa, origem):
    """Paradas a partir dos minutos parados seguidos com a mesma causa."""
    out, atual = [], None
    for t, c in minutos_com_causa:
        if c and atual and atual["causa"] == c and atual["fim"] == t:
            atual["fim"] = t + MINUTO
        else:
            if atual:
                out.append(atual)
            atual = {"site": site, "inicio": t, "fim": t + MINUTO, "causa": c, "origem": origem} if c else None
    if atual:
        out.append(atual)
    return out


def sao_paulo(sem):
    """CLP: contadores do minuto em registradores e um registro da última parada com relógio adiantado."""
    causa = _paradas_por_minuto(sem, "sao-paulo")
    corr = CorrecaoDeRelogio(sp.TZ)
    contagens, paradas, ultimo_reg = [], [], None
    fim_por_inicio = {p.inicio: p for p in sem.paradas if p.site == "sao-paulo"}
    log = None
    for m in (x for x in sem.minutos if x.site == "sao-paulo"):
        agora = m.ts + MINUTO                                              # o gateway lê quando o minuto fecha
        if m.ts in fim_por_inicio:
            p = fim_por_inicio[m.ts]
            log = (CODIGO_SP[p.causa], sp.hora_local_clp(p.inicio), sp.hora_local_clp(p.fim), p.fim)
        regs = {"contadores": [m.lidas, m.no_read, m.desvio_falho, m.rampa_cheia, m.rodando_s],
                "relogio": sp.hora_local_clp(agora),
                "ultima_parada": log[:3] if log and log[3] <= agora else None}
        # gateway
        corr.medir(regs["relogio"], agora)
        lidas, nr, df, rc, rs = regs["contadores"]
        contagens.append({"site": "sao-paulo", "ts": agora - MINUTO, "lidas": lidas, "no_read": nr, "desvio_falho": df,
                          "rampa_cheia": rc, "rodando_s": rs, "qualidade": "GOOD", "origem": "gateway NTP"})
        if regs["ultima_parada"] and regs["ultima_parada"] != ultimo_reg:
            ultimo_reg = regs["ultima_parada"]
            cod, ini, fim = ultimo_reg
            paradas.append({"site": "sao-paulo", "inicio": corr.corrigir(ini), "fim": corr.corrigir(fim),
                            "causa": DE_SP[cod], "origem": "registro do CLP, relógio corrigido"})
    return contagens, paradas


def irlanda(sem):
    """Node-RED: uma mensagem JSON por minuto, hora local sem offset, causa em inglês."""
    causa = _paradas_por_minuto(sem, "irlanda")
    res = ResolvedorDeHoraRepetida(ie.TZ)
    contagens, mins = [], []
    for seq, m in enumerate((x for x in sem.minutos if x.site == "irlanda"), start=1):
        local = m.ts.astimezone(ZoneInfo(ie.TZ)).replace(tzinfo=None)
        msg = json.dumps({"seq": seq, "ts": local.isoformat(), "good_reads": m.lidas, "no_reads": m.no_read,
                          "missorts": m.desvio_falho, "lane_full": m.rampa_cheia, "run_s": m.rodando_s,
                          "stop_reason": TEXTO_IE.get(causa.get(m.ts))})
        d = json.loads(msg)
        t, q = res.resolver(d["seq"], datetime.fromisoformat(d["ts"]))
        contagens.append({"site": "irlanda", "ts": t, "lidas": d["good_reads"], "no_read": d["no_reads"],
                          "desvio_falho": d["missorts"], "rampa_cheia": d["lane_full"], "rodando_s": d["run_s"],
                          "qualidade": q, "origem": "origem, hora local resolvida"})
        mins.append((t, DE_IE.get(d["stop_reason"])))
    return contagens, _juntar("irlanda", mins, "minutos parados da origem")


def mexico(sem):
    """Script legado: CSV com uma linha por sinal por minuto, data dd/mm/aaaa, causa em espanhol."""
    causa = _paradas_por_minuto(sem, "mexico")
    linhas = []
    for m in (x for x in sem.minutos if x.site == "mexico"):
        local = m.ts.astimezone(ZoneInfo(mx.TZ))
        f, h = local.strftime("%d/%m/%Y"), local.strftime("%H:%M:%S")
        for etq, v in [("lecturas_ok", m.lidas), ("sin_lectura", m.no_read), ("desvio_fallido", m.desvio_falho),
                       ("rampa_llena", m.rampa_cheia), ("seg_operando", m.rodando_s),
                       ("causa_parada", TEXTO_MX.get(causa.get(m.ts), ""))]:
            linhas.append(f"{f};{h};{etq};{v}")
    # gateway
    por_ts = {}
    for ln in linhas:
        f, h, etq, v = ln.split(";")
        t = local_para_utc(datetime.strptime(f"{f} {h}", "%d/%m/%Y %H:%M:%S"), mx.TZ)
        por_ts.setdefault(t, {})[etq] = v
    contagens, mins = [], []
    for t in sorted(por_ts):
        r = por_ts[t]
        contagens.append({"site": "mexico", "ts": t, "lidas": int(r["lecturas_ok"]), "no_read": int(r["sin_lectura"]),
                          "desvio_falho": int(r["desvio_fallido"]), "rampa_cheia": int(r["rampa_llena"]),
                          "rodando_s": int(r["seg_operando"]), "qualidade": "UNCERTAIN", "origem": "arquivo CSV, hora local"})
        mins.append((t, DE_MX.get(r["causa_parada"])))
    return contagens, _juntar("mexico", mins, "minutos parados do arquivo")


def normalizar(semente=7):
    sem = gerar(semente)
    contagens, paradas = [], []
    for f in (sao_paulo, irlanda, mexico):
        c, p = f(sem)
        contagens += c; paradas += p
    return sem, contagens, paradas
