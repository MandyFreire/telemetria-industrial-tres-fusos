"""Servidor OPC UA central. Cada valor sai com SourceTimestamp em UTC, como o OPC UA define."""
from asyncua import Server, ua


async def criar(endpoint="opc.tcp://127.0.0.1:4841/tres-fusos/"):
    srv = Server()
    await srv.init()
    srv.set_endpoint(endpoint)
    ns = await srv.register_namespace("urn:tres-fusos:didatico")
    sites = await srv.nodes.objects.add_folder(ns, "Sites")
    nos = {}
    for site in ("sao-paulo", "irlanda", "mexico"):
        f = await sites.add_folder(ns, site)
        sorter = await f.add_object(ns, "sorter01")
        for sinal in ("velocidade", "caixas_total", "estado"):
            nos[f"{site}/sorter01/{sinal}"] = await sorter.add_variable(ns, sinal, 0.0)
    return srv, nos


async def publicar(srv, nos, amostra):
    no = nos.get(amostra.tag)
    if no is None:
        return
    q = {"GOOD": ua.StatusCodes.Good, "UNCERTAIN": ua.StatusCodes.Uncertain, "BAD": ua.StatusCodes.Bad}[amostra.qualidade]
    dv = ua.DataValue(ua.Variant(float(amostra.valor), ua.VariantType.Double), StatusCode=ua.StatusCode(q),
                      SourceTimestamp=amostra.ts_utc)
    await srv.write_attribute_value(no.nodeid, dv)
