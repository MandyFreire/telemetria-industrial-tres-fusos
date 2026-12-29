"""Ponte para a AWS. Preparada e testada localmente, ainda sem deploy.

Converte amostras normalizadas para o corpo de BatchPutAssetPropertyValue do AWS IoT SiteWise
e para um tópico MQTT do AWS IoT Core. Sem credenciais aqui, nada é enviado.
"""


def topico(amostra):
    return f"tres-fusos/{amostra.site}/sorter01/{amostra.sinal}"


LIMITE_POR_CHAMADA = 10      # BatchPutAssetPropertyValue aceita até 10 entries por chamada
# O SiteWise só aceita timestamps de até 7 dias atrás e 10 minutos à frente do momento do envio.
# O cenário de 31/10/2027 precisa ser reproduzido deslocado para "agora" antes de ir para a AWS.


def lotes(entries):
    for i in range(0, len(entries), LIMITE_POR_CHAMADA):
        yield entries[i:i + LIMITE_POR_CHAMADA]


def deslocar_para_agora(amostras, agora):
    """Mantém os intervalos entre as amostras e leva a última para o instante do envio."""
    from dataclasses import replace
    delta = agora - max(a.ts_utc for a in amostras)
    return [replace(a, ts_utc=a.ts_utc + delta) for a in amostras]


def sitewise_entries(amostras):
    entries = []
    for i, a in enumerate(amostras):
        seg = int(a.ts_utc.timestamp())
        nanos = int(round((a.ts_utc.timestamp() - seg) * 1e9))
        entries.append({
            "entryId": f"e{i}",
            "propertyAlias": "/" + a.tag,
            "propertyValues": [{"value": {"doubleValue": float(a.valor)},
                                "timestamp": {"timeInSeconds": seg, "offsetInNanos": nanos},
                                "quality": a.qualidade}],
        })
    return entries
