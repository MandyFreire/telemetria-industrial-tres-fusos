"""Gera results/antes_depois.png a partir de results/grafico.json."""
import json
from datetime import datetime
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

R = Path(__file__).parent / "results"
g = json.loads((R / "grafico.json").read_text())
COR = {"sao-paulo": "#2e86ab", "irlanda": "#2a9d8f", "mexico": "#e9a23b"}
NOME = {"sao-paulo": "São Paulo (Modbus TCP)", "irlanda": "Irlanda (MQTT)", "mexico": "México (CSV)"}


def lt(s):
    return datetime.fromisoformat(s) if "T" in s else datetime.strptime(s, "%d/%m/%Y %H:%M:%S")


plt.rcParams.update({"font.family": "DejaVu Sans", "figure.facecolor": "#fbfaf7", "axes.facecolor": "#fbfaf7"})
fig, ax = plt.subplots(2, 1, figsize=(10, 6.4))
for i, s in enumerate(COR):
    pts = [(lt(t), e) for site, t, e in g["ingenuo"] if site == s]
    ax[0].fill_between([p[0] for p in pts], i, [i + 0.8 * (1 - p[1]) for p in pts], step="post", color=COR[s], alpha=0.8)
    pts = [(datetime.fromisoformat(t), v) for t, v in g["normalizado"][s]]
    ax[1].fill_between([p[0] for p in pts], i, [i + 0.8 * (1 - p[1]) for p in pts], step="post", color=COR[s], alpha=0.8)
for a, t in zip(ax, ["Antes. Cada site no próprio relógio, a mesma parada espalhada por 6 horas",
                     "Depois. Tudo em UTC, as três paradas no mesmo segundo, 01:30:00 UTC"]):
    a.set_yticks([0.4, 1.4, 2.4], [NOME[s] for s in COR]); a.set_title(t, loc="left", fontsize=11, weight="bold")
    a.grid(alpha=0.25, axis="x")
ax[0].set_xlabel("hora local de cada site, lida como se fosse uma hora só")
ax[1].set_xlabel("UTC, 31/10/2027")
fig.text(0.01, 0.01, "Faixa colorida  sorter parado.  Cenário didático, dados simulados", fontsize=8, color="#8c959f")
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(R / "antes_depois.png", dpi=110)
print("ok")
