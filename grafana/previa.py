"""Prévia estática do dashboard, desenhada com matplotlib a partir das MESMAS consultas SQL do Grafana.

Serve para o README e para o GIF quando não há um Grafana rodando. O painel real é o JSON em grafana/dashboards.
    PG_DSN="..." python grafana/previa.py
"""
import os, sys
from pathlib import Path
from zoneinfo import ZoneInfo
import psycopg
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import matplotlib.dates as md
sys.path.insert(0, str(Path(__file__).parent))
import consultas as q

JANELA = "ts BETWEEN '2027-10-31T00:30:00Z' AND '2027-10-31T02:30:00Z'"
FUNDO, PAINEL, BORDA, TXT, TXT2 = "#f4f5f5", "#ffffff", "#dcdee0", "#24292e", "#6a737d"
CINZA, AMBAR = "#8e8e8e", "#e0a800"
CORES = {"São Paulo": "#4a6fa5", "Irlanda": "#2f8f83", "México": "#9c6b30"}


def rodar(sql):
    with psycopg.connect(os.environ["PG_DSN"]) as c, c.cursor() as cur:
        cur.execute(sql.replace("$__timeFilter(ts)", JANELA)); return cur.fetchall()


def painel(fig, ret, titulo):
    ax = fig.add_axes(ret); ax.set_facecolor(PAINEL)
    for s in ax.spines.values(): s.set_color(BORDA)
    ax.set_title(titulo, loc="left", fontsize=9.5, color=TXT, pad=4)
    ax.tick_params(colors=TXT2, labelsize=8)
    return ax


def desenhar(fuso="UTC", saida="previa_dashboard.png", ate=None):
    tz = ZoneInfo(fuso)
    fig = plt.figure(figsize=(12, 7.2), facecolor=FUNDO)
    fig.text(0.015, 0.965, "Telemetria em três fusos", fontsize=13, weight="bold", color=TXT)
    fig.text(0.015, 0.935, f"Guardado em UTC, mostrado na hora de quem olha.  Fuso desta tela  {fuso}.  Projeto didático, dados simulados",
             fontsize=9, color=TXT2)
    estados = rodar(q.ESTADO_LINHA_DO_TEMPO)
    if ate is not None:
        estados = [r for r in estados if r[0] <= ate]
    for i, nome in enumerate(q.SITES.values()):
        ax = painel(fig, [0.015 + i * 0.328, 0.78, 0.31, 0.12], f"{nome}, estado agora"); ax.set_xticks([]); ax.set_yticks([])
        ult = [v for t, m, v in estados if m == nome]
        rodando = (ult[-1] if ult else 1) == 1
        ax.set_facecolor(CINZA if rodando else AMBAR)
        ax.text(0.5, 0.45, "RODANDO" if rodando else "PARADO", ha="center", va="center", fontsize=18, weight="bold", color="white", transform=ax.transAxes)
    ax = painel(fig, [0.085, 0.47, 0.90, 0.26], "Estado dos três sorters, no mesmo relógio")
    for i, nome in enumerate(q.SITES.values()):
        pts = [(t.astimezone(tz), v) for t, m, v in estados if m == nome]
        for (t0, v), (t1, _) in zip(pts, pts[1:]):
            ax.barh(i, (t1 - t0).total_seconds() / 86400, left=md.date2num(t0), color=CINZA if v == 1 else AMBAR, height=0.7, linewidth=0)
    ax.set_yticks(range(3), list(q.SITES.values())); ax.invert_yaxis()
    ax.xaxis.set_major_formatter(md.DateFormatter("%d/%m %H:%M", tz=tz))
    ax.set_xlim(md.date2num(rodar("SELECT min(ts) FROM telemetria WHERE " + JANELA)[0][0].astimezone(tz)),
                md.date2num(rodar("SELECT max(ts) FROM telemetria WHERE " + JANELA)[0][0].astimezone(tz)))
    xl = ax.get_xlim()
    ax2 = painel(fig, [0.05, 0.07, 0.585, 0.33], "Velocidade da esteira (m/s)")
    for t, m, v in []: pass
    vel = rodar(q.VELOCIDADE)
    for nome, c in CORES.items():
        pts = [(t.astimezone(tz), v) for t, m, v in vel if m == nome and (ate is None or t <= ate)]
        ax2.plot([p[0] for p in pts], [p[1] for p in pts], color=c, lw=1.6, label=nome)
    ax2.set_xlim(xl); ax2.set_ylim(-0.1, 2.5); ax2.grid(color=BORDA, lw=0.6)
    ax2.xaxis.set_major_formatter(md.DateFormatter("%H:%M", tz=tz)); ax2.legend(fontsize=8, frameon=False, loc="lower left")
    t3 = painel(fig, [0.655, 0.07, 0.33, 0.33], "Tempo parado e qualidade na janela"); t3.axis("off")
    t3.set_title("Tempo parado e qualidade na janela", loc="left", fontsize=9.5, color=TXT)
    y = 0.88
    for site, minutos, primeira in rodar(q.MINUTOS_PARADO):
        t3.text(0.02, y, f"{site}", fontsize=9.5, color=TXT, transform=t3.transAxes)
        t3.text(0.40, y, f"{minutos} min parado", fontsize=9.5, color=TXT2, transform=t3.transAxes)
        t3.text(0.72, y, f"desde {primeira.astimezone(tz):%H:%M:%S}", fontsize=9.5, color=TXT2, transform=t3.transAxes)
        y -= 0.13
    y -= 0.05
    agg = {}
    for site, ql, origem, n in rodar(q.QUALIDADE):
        agg[(site, ql)] = agg.get((site, ql), 0) + n
    for (site, ql), n in agg.items():
        if True:
            t3.text(0.02, y, f"{site}  {ql}  {n} amostras", fontsize=8.5, color=AMBAR if ql != "GOOD" else TXT2, transform=t3.transAxes); y -= 0.085
    fig.text(0.015, 0.015, "Prévia estática desenhada com as mesmas consultas SQL do dashboard do Grafana em grafana/dashboards/tres-fusos.json",
             fontsize=7.5, color=TXT2)
    out = Path(__file__).parent.parent / "results" / saida
    fig.savefig(out, dpi=100, facecolor=FUNDO); plt.close(fig)
    return out


if __name__ == "__main__":
    for fz, nome in [("UTC", "previa_dashboard_utc.png"), ("America/Sao_Paulo", "previa_dashboard_sao_paulo.png"),
                     ("Europe/Dublin", "previa_dashboard_dublin.png")]:
        print(desenhar(fz, nome))
