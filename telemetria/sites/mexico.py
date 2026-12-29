"""México. Script antigo que gera um CSV a cada 5 minutos e deixa numa pasta de FTP.

Data em dd/mm/aaaa, hora local, velocidade em metros por minuto, nomes em espanhol, sem qualidade do dado.
"""
from zoneinfo import ZoneInfo

TZ = "America/Mexico_City"
CABECALHO = "fecha;hora;etiqueta;valor\n"


def linhas(sorter, t_utc):
    local = t_utc.astimezone(ZoneInfo(TZ))
    f, h = local.strftime("%d/%m/%Y"), local.strftime("%H:%M:%S")
    return [
        f"{f};{h};velocidad_banda;{sorter.velocidade * 60:.1f}",
        f"{f};{h};cajas_total;{int(sorter.caixas)}",
        f"{f};{h};estado;{'OPERANDO' if sorter.estado else 'DETENIDO'}",
    ]
