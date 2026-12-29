"""Roda o cenário, confere os critérios de aceite e grava as evidências em results/.

    python run.py
"""
import asyncio, csv, json
from datetime import datetime, timedelta
from pathlib import Path

from telemetria import planta
from telemetria.cenario import rodar, LINK_IE_FORA, LOTE_MX_DUPLICADO
from telemetria.sites import sao_paulo as sp, irlanda as ie
from telemetria.aws import sitewise_entries

RES = Path(__file__).parent / "results"

# Critérios escritos antes de rodar. O cenário não é ajustado para passar.
CRITERIOS = {
    "C1": "As três paradas do incidente comum (WMS fora às 01:30:00 UTC) aparecem no dado normalizado a no máximo 30 s de 01:30:00 UTC",
    "C2": "Irlanda, todas as mensagens da hora repetida (saída do horário de verão) ficam no instante UTC certo, erro zero",
    "C3": "São Paulo, o carimbo de parada feito pelo relógio adiantado do CLP fica a no máximo 2 s da hora certa depois da correção",
    "C4": "México, o lote reenviado em duplicidade não gera nenhuma amostra repetida",
    "C5": "Irlanda, nenhuma mensagem perdida durante os 25 min de link fora, e a série final fica em ordem de tempo da origem",
    "C6": "Velocidade nominal dos três sorters em m/s a no máximo 1 % do valor real, apesar de m/s, pés por minuto e metros por minuto",
    "C7": "OPC UA, o SourceTimestamp lido por um cliente é igual ao instante UTC da última amostra normalizada",
    "C8": "Sem normalização, usando a hora local de cada site, as três paradas aparecem espalhadas por mais de 5 horas",
}


def primeira_parada(serie):
    for a in serie:
        if a.sinal == "estado" and a.valor == 0:
            return a.ts_utc


def main():
    sorters, hist, ev, borda, lidos = asyncio.run(rodar(RES / "ftp_mexico"))
    r = {}
    alvo = planta.WMS_FORA[0]
    paradas = {s: primeira_parada(hist.serie(f"{s}/sorter01/estado")) for s in sorters}
    erro = {s: abs((t - alvo).total_seconds()) for s, t in paradas.items()}
    r["C1"] = (all(e <= 30 for e in erro.values()), {s: f"{paradas[s]:%H:%M:%S} UTC, {erro[s]:.0f} s" for s in paradas})

    amb = [a for a in hist.serie("irlanda/sorter01/estado")
           if datetime(2027, 10, 31, 0, 0) <= a.ts_utc.replace(tzinfo=None) < datetime(2027, 10, 31, 2, 0)]
    verdade = set(ev["verdade_ie"].values())
    erradas = [a for a in hist.serie("irlanda/sorter01/estado") if a.ts_utc not in verdade]
    from telemetria.relogio import local_para_utc
    from zoneinfo import ZoneInfo
    sem = sum(1 for t in ev["verdade_ie"].values()
              if local_para_utc(t.astimezone(ZoneInfo(ie.TZ)).replace(tzinfo=None), ie.TZ, 0) != t)
    incertas = sum(1 for a in hist.serie("irlanda/sorter01/estado") if a.qualidade == "UNCERTAIN")
    r["C2"] = (len(erradas) == 0, f"{len(erradas)} no instante errado. Sem o resolvedor, {sem} mensagens cairiam 1 h antes. {incertas} marcadas UNCERTAIN")

    up = [a for a in hist.serie("sao-paulo/sorter01/ultima_parada")]
    e_sp = abs((up[0].ts_utc - alvo).total_seconds()) if up else None
    r["C3"] = (e_sp is not None and e_sp <= 2, f"relógio do CLP {sp.DERIVA.seconds // 60} min adiantado, erro depois da correção {e_sp:.0f} s")

    n_mx = len(hist.serie("mexico/sorter01/estado"))
    dup_mx = sum(v for k, v in hist.duplicadas_por_tag.items() if k.startswith("mexico/"))
    r["C4"] = (dup_mx > 0 and n_mx == len({a.ts_utc for a in hist.serie('mexico/sorter01/estado')}),
               f"{dup_mx} linhas repetidas do lote reenviado descartadas, {n_mx} amostras únicas de estado")

    n_env = len(ev["verdade_ie"]); n_cheg = len(set(ev["chegada_ie"]))
    s_ie = hist.serie("irlanda/sorter01/estado")
    ordenada = all(a.ts_utc < b.ts_utc for a, b in zip(s_ie, s_ie[1:]))
    r["C5"] = (n_cheg == n_env and ordenada,
               f"{n_env} enviadas, {n_cheg} recebidas, maior fila na borda {borda.maior_fila} mensagens, série em ordem {ordenada}")

    vel = {}
    for s in sorters:
        v = [a.valor for a in hist.serie(f"{s}/sorter01/velocidade")]
        vel[s] = max(v)
    erro_v = {s: abs(vel[s] - planta.NOMINAL[s]) / planta.NOMINAL[s] * 100 for s in vel}
    r["C6"] = (all(e <= 1 for e in erro_v.values()), {s: f"{vel[s]:.3f} m/s, erro {erro_v[s]:.2f} %" for s in vel})

    dif = {}
    for tag, ts in lidos.items():
        ult = hist.serie(tag)[-1].ts_utc
        ts = ts if ts.tzinfo else ts.replace(tzinfo=ult.tzinfo)
        dif[tag] = abs((ts - ult).total_seconds())
    r["C7"] = (all(d == 0 for d in dif.values()), f"{len(dif)} variáveis conferidas, maior diferença {max(dif.values()):.0f} s")

    ing = {}
    for site, ts, est in ev["ingenuo"]:
        if est == 0 and site not in ing:
            ing[site] = ts if isinstance(ts, datetime) else (
                datetime.fromisoformat(ts) if "T" in ts else datetime.strptime(ts, "%d/%m/%Y %H:%M:%S"))
    espalhamento = (max(ing.values()) - min(ing.values())).total_seconds() / 3600
    r["C8"] = (espalhamento > 5, {**{s: f"{t:%d/%m %H:%M:%S} hora local" for s, t in ing.items()}, "espalhamento": f"{espalhamento:.1f} h"})

    RES.mkdir(exist_ok=True)
    saida = [{"id": k, "criterio": CRITERIOS[k], "passou": bool(v[0]), "medido": v[1]} for k, v in r.items()]
    (RES / "verificacoes.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2))
    with open(RES / "normalizado.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["tag", "ts_utc", "valor", "unidade", "qualidade", "origem_do_tempo"])
        for tag in sorted(hist.series):
            for a in hist.serie(tag):
                w.writerow([tag, a.ts_utc.isoformat(), a.valor, a.unidade, a.qualidade, a.origem])
    exemplo = sitewise_entries([hist.serie(f"{s}/sorter01/estado")[0] for s in sorters])
    (RES / "exemplo_sitewise.json").write_text(json.dumps({"entries": exemplo}, ensure_ascii=False, indent=2))
    # dados para o gráfico antes e depois
    graf = {"ingenuo": [(s, (t if isinstance(t, str) else t.isoformat()), e) for s, t, e in ev["ingenuo"]],
            "normalizado": {s: [(a.ts_utc.isoformat(), a.valor) for a in hist.serie(f"{s}/sorter01/estado")] for s in sorters}}
    (RES / "grafico.json").write_text(json.dumps(graf))
    for x in saida:
        print(("PASSOU " if x["passou"] else "FALHOU ") + x["id"], x["medido"])
    print(sum(x["passou"] for x in saida), "de", len(saida))


if __name__ == "__main__":
    main()
