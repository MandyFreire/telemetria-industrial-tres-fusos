"""Gateway do México. Lê os CSV da pasta de FTP, entende dd/mm/aaaa e converte metros por minuto."""
from datetime import datetime
from pathlib import Path
from ..model import Amostra
from ..relogio import local_para_utc
from ..sites import mexico as mx

MAPA = {"velocidad_banda": ("velocidade", lambda v: float(v) / 60),
        "cajas_total": ("caixas_total", lambda v: int(v)),
        "estado": ("estado", lambda v: 1 if v == "OPERANDO" else 0)}


def ler(caminho: Path, formato_data="%d/%m/%Y"):
    out = []
    for n, linha in enumerate(caminho.read_text().splitlines()):
        if n == 0 or not linha.strip():
            continue
        fecha, hora, etiqueta, valor = linha.split(";")
        local = datetime.strptime(f"{fecha} {hora}", f"{formato_data} %H:%M:%S")
        sinal, conv = MAPA[etiqueta]
        # o CSV não traz qualidade. Sem informação, a amostra entra como UNCERTAIN, nunca como GOOD por padrão
        out.append(Amostra("mexico", sinal, conv(valor), local_para_utc(local, mx.TZ), "UNCERTAIN", "arquivo CSV, hora local"))
    return out
