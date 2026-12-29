"""Prévia estática do painel do supervisor, desenhada com as MESMAS consultas SQL do JSON do Grafana.

    PG_DSN="..." python grafana/previa_supervisor.py
"""
import os, sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import psycopg
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import matplotlib.dates as md
sys.path.insert(0, str(Path(__file__).parent))
import supervisor_consultas as q

FUNDO, PAINEL, BORDA, TXT, TXT2 = "#f4f5f5", "#ffffff", "#dcdee0", "#24292e", "#6a737d"
CINZA, AMBAR, VERMELHO = "#8e8e8e", "#e0a800", "#c4162a"
TZ = {"sao-paulo": "America/Sao_Paulo", "irlanda": "Europe/Dublin", "mexico": "America/Mexico_City"}
NOME = {"sao-paulo": "São Paulo", "irlanda": "Irlanda", "mexico": "México"}


def rodar(sql, site, agora):
    sql = sql.replace("$__timeTo()", f"'{agora:%Y-%m-%dT%H:%M:%SZ}'")    # texto sem tipo, como o Grafana faz
    sql = sql.replace("$site", site)
    with psycopg.connect(os.environ["PG_DSN"]) as c, c.cursor() as cur:
        cur.execute(sql); cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def caixa(fig, ret, titulo):
    ax = fig.add_axes(ret); ax.set_facecolor(PAINEL)
    for s in ax.spines.values(): s.set_color(BORDA)
    ax.set_title(titulo, loc="left", fontsize=9.5, color=TXT, pad=4); ax.tick_params(colors=TXT2, labelsize=8)
    return ax


def texto_tabela(ax, linhas, cols, xs, tam=8.5, cor_cel=None):
    ax.set_xticks([]); ax.set_yticks([])
    y = 0.9
    for c, x in zip(cols, xs):
        ax.text(x, y, c, fontsize=tam, color=TXT2, weight="bold", transform=ax.transAxes)
    for r in linhas:
        y -= 0.11
        if y < 0.02: break
        for c, x in zip(cols, xs):
            cor = cor_cel(c, r[c]) if cor_cel else TXT
            ax.text(x, y, str(r[c]), fontsize=tam, color=cor, transform=ax.transAxes)


def cor_meta(v):
    v = float(v)
    return VERMELHO if v < 90 else AMBAR if v < 100 else CINZA


def desenhar(site, agora, saida):
    tz = ZoneInfo(TZ[site])
    fig = plt.figure(figsize=(13, 8.2), facecolor=FUNDO)
    fig.text(0.012, 0.968, f"Supervisor do turno, sorter  |  Site  {NOME[site]}", fontsize=13, weight="bold", color=TXT)
    fig.text(0.012, 0.943, f"Agora  {agora.astimezone(tz):%d/%m/%Y %H:%M} hora local ({agora:%H:%M} UTC).  Turno fechado na hora local, dado guardado em UTC.  "
             "Metas, taxas e causas são exemplo ilustrativo", fontsize=8.5, color=TXT2)
    t = rodar(q.TURNO_ATUAL, site, agora)[0]
    itens = [("Turno (hora local)", t["Turno (hora local)"], CINZA),
             ("Duração real", f"{t['Duração real (h)']} h", CINZA if float(t["Duração real (h)"]) == 8 else AMBAR),
             ("Caixas no turno", f"{t['Caixas no turno']:,}".replace(",", "."), CINZA),
             ("% da meta até agora", f"{t['% da meta até agora']} %", cor_meta(t["% da meta até agora"] or 0)),
             ("Projeção no fim", f"{int(t['Projeção no fim do turno']):,}".replace(",", "."), CINZA),
             ("Meta do turno", f"{int(t['Meta do turno']):,}".replace(",", "."), CINZA),
             ("Minutos parado", f"{t['Minutos parado no turno']}", CINZA if int(t["Minutos parado no turno"]) < 15 else AMBAR)]
    larg = [0.27, 0.09, 0.12, 0.13, 0.12, 0.12, 0.13]
    x = 0.012
    for (nome, val, cor), w in zip(itens, larg):
        ax = fig.add_axes([x, 0.80, w - 0.006, 0.115]); ax.set_facecolor(cor); ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values(): s.set_visible(False)
        ax.text(0.05, 0.78, nome, fontsize=8.5, color="white", transform=ax.transAxes)
        ax.text(0.05, 0.25, val, fontsize=11 if nome.startswith("Turno") else 17, weight="bold", color="white", transform=ax.transAxes)
        x += w
    al = rodar(q.ALARMES, site, agora)
    ax = caixa(fig, [0.012, 0.56, 0.40, 0.19], "Alarmes ativos")
    if al:
        texto_tabela(ax, al, ["Alarme", "Detalhe", "Desde (local)"], [0.02, 0.36, 0.76], cor_cel=lambda c, v: VERMELHO if c == "Alarme" else TXT)
    else:
        ax.set_xticks([]); ax.set_yticks([]); ax.text(0.5, 0.45, "Nenhum alarme ativo", ha="center", color=TXT2, fontsize=11, transform=ax.transAxes)
    pc = rodar(q.PARADAS_POR_CAUSA, site, agora)
    ax = caixa(fig, [0.47, 0.56, 0.22, 0.19], "Paradas do turno por causa (min)")
    if pc:
        ax.barh([r["Causa"] for r in pc][::-1], [float(r["Minutos perdidos"]) for r in pc][::-1], color=AMBAR)
        for i, r in enumerate(pc[::-1]): ax.text(float(r["Minutos perdidos"]), i, f" {r['Minutos perdidos']}", va="center", fontsize=8, color=TXT)
        ax.tick_params(axis="y", labelsize=8)
    else:
        ax.set_xticks([]); ax.set_yticks([]); ax.text(0.5, 0.45, "Sem paradas no turno", ha="center", color=TXT2, transform=ax.transAxes)
    pl = rodar(q.PARADAS_LISTA, site, agora)
    ax = caixa(fig, [0.70, 0.56, 0.288, 0.19], "Paradas do turno")
    texto_tabela(ax, pl, ["Início (local)", "Fim (local)", "Minutos", "Causa"], [0.02, 0.30, 0.52, 0.66], tam=8)
    ch = rodar(q.CAIXAS_POR_HORA, site, agora)
    ax = caixa(fig, [0.04, 0.30, 0.51, 0.21], "Caixas por hora contra a meta, últimas 24 h")
    xs = [r["time"].astimezone(tz) for r in ch]
    ax.bar(xs, [r["Caixas por hora"] for r in ch], width=0.035, color=[CINZA if r["Caixas por hora"] >= r["Meta por hora"] else AMBAR for r in ch])
    ax.plot(xs, [r["Meta por hora"] for r in ch], color=TXT, ls="--", lw=1.2, label="meta")
    ax.xaxis.set_major_formatter(md.DateFormatter("%H:%M", tz=tz)); ax.set_ylim(0, max(r["Meta por hora"] for r in ch) * 1.25)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    qs = rodar(q.QUALIDADE_DA_SEPARACAO, site, agora)
    ax = caixa(fig, [0.60, 0.30, 0.388, 0.21], "No-read e desvio não executado (%), a cada 15 min")
    xs = [r["time"].astimezone(tz) for r in qs]
    ax.axhspan(1, 4, color="#f2cc0c", alpha=0.15); ax.axhline(1, color=AMBAR, lw=1, ls="--")
    ax.plot(xs, [float(r["No-read %"] or 0) for r in qs], color="#4a6fa5", lw=1.4, label="no-read")
    ax.plot(xs, [float(r["Desvio não executado %"] or 0) for r in qs], color="#9c6b30", lw=1.2, label="desvio não executado")
    ax.set_ylim(0, 3.5); ax.xaxis.set_major_formatter(md.DateFormatter("%H:%M", tz=tz)); ax.legend(fontsize=8, frameon=False, loc="upper left")
    hs = rodar(q.HISTORICO_TURNOS, site, agora)
    ax = caixa(fig, [0.012, 0.035, 0.62, 0.22], "Últimos turnos")
    texto_tabela(ax, hs, ["Dia", "Turno", "Horas", "Caixas", "Meta", "% da meta", "Min parado", "Maior causa"],
                 [0.01, 0.08, 0.17, 0.25, 0.37, 0.48, 0.60, 0.72], tam=8,
                 cor_cel=lambda c, v: cor_meta(v) if c == "% da meta" else (AMBAR if c == "Horas" and float(v) != 8 else TXT))
    sd = rodar(q.SAUDE_DO_DADO, site, agora)[0]
    ax = caixa(fig, [0.65, 0.035, 0.338, 0.22], "Saúde do dado"); ax.set_xticks([]); ax.set_yticks([])
    for i, (k, v) in enumerate(sd.items()):
        ax.text(0.03, 0.75 - i * 0.25, k, fontsize=8.5, color=TXT2, transform=ax.transAxes)
        ax.text(0.03, 0.64 - i * 0.25, str(v), fontsize=10, color=TXT, transform=ax.transAxes)
    fig.text(0.012, 0.008, "Prévia estática desenhada com as mesmas consultas SQL do painel grafana/dashboards/supervisor-turno.json", fontsize=7.5, color=TXT2)
    out = Path(__file__).parent.parent / "results" / saida
    fig.savefig(out, dpi=100, facecolor=FUNDO); plt.close(fig); return out


if __name__ == "__main__":
    u = lambda *a: datetime(*a, tzinfo=timezone.utc)
    print(desenhar("irlanda", u(2027, 10, 31, 5, 0), "supervisor_irlanda_noite_9h.png"))
    print(desenhar("mexico", u(2027, 10, 31, 12, 30), "supervisor_mexico_no_read.png"))
    print(desenhar("sao-paulo", u(2027, 10, 31, 1, 35), "supervisor_sao_paulo_wms.png"))
