"""Consultas da visão geral. $__timeTo() é o "agora" do painel, como no painel do supervisor.

OEE = Disponibilidade x Desempenho x Qualidade, com a conta explicada em ARQUITETURA.md.
"""
import supervisor_consultas as sup

SITES = {"sao-paulo": "São Paulo", "irlanda": "Irlanda", "mexico": "México"}
AGORA = "$__timeTo()::timestamptz"

ESTADO = f"""SELECT CASE WHEN p.causa = 'Parada planejada' THEN 'PLANEJADA' WHEN p.causa IS NOT NULL THEN 'PARADO'
            WHEN u.ultimo IS NULL OR u.ultimo < {AGORA} - interval '3 minutes' THEN 'SEM DADO' ELSE 'RODANDO' END AS "Estado",
       coalesce(p.causa || ', há ' || round(EXTRACT(EPOCH FROM ({AGORA} - p.inicio)) / 60) || ' min',
                CASE WHEN u.ultimo < {AGORA} - interval '3 minutes' THEN 'último dado há ' || round(EXTRACT(EPOCH FROM ({AGORA} - u.ultimo)) / 60) || ' min' END,
                'sem parada') AS "Motivo",
       to_char({AGORA} AT TIME ZONE s.tz, 'DD/MM HH24:MI') AS "Hora local"
FROM site_config s
LEFT JOIN parada p ON p.site = s.site AND p.inicio <= {AGORA} AND p.fim > {AGORA}
LEFT JOIN LATERAL (SELECT max(ts) AS ultimo FROM contagem c WHERE c.site = s.site AND c.ts <= {AGORA}) u ON true
WHERE s.site = '{{site}}'"""

# Tempo planejado = minutos recebidos fora de parada planejada. Desempenho limitado a 100 %.
_CONTA = """SELECT t.site, t.nome, t.turno, t.dia_local, t.inicio_utc, t.inicio_utc AT TIME ZONE t.tz AS ordem, t.meta_caixas_h,
       count(*) * 60.0 AS planejado_s, sum(rodando_s) AS rodando_s, sum(total) AS total, sum(boas) AS boas, n.caixas_h_nominal
  FROM t JOIN minuto_oee m ON m.site = t.site AND m.ts >= t.inicio_utc AND m.ts < least(t.fim_utc, $__timeTo()::timestamptz) AND NOT m.planejada
  JOIN oee_config n ON n.site = t.site GROUP BY 1, 2, 3, 4, 5, 6, 7, n.caixas_h_nominal"""
_FATORES = """SELECT *, rodando_s / planejado_s AS d,
       least(1, total * 3600.0 / nullif(rodando_s * caixas_h_nominal, 0)) AS p, boas::numeric / nullif(total, 0) AS q FROM k"""

OEE_TURNO = f"""WITH t AS (SELECT * FROM turno WHERE inicio_utc <= {AGORA} AND fim_utc > {AGORA}),
k AS ({_CONTA}), f AS ({_FATORES})
SELECT site, nome AS "Site", turno AS "Turno", round(100 * d * p * q, 1) AS "OEE %", round(100 * d, 1) AS "Disponibilidade %",
       round(100 * p, 1) AS "Desempenho %", round(100 * q, 1) AS "Qualidade %", total AS "Caixas",
       round(100 * total / (meta_caixas_h * EXTRACT(EPOCH FROM ({AGORA} - inicio_utc)) / 3600)) AS "% da meta"
FROM f ORDER BY nome"""

# Só turnos fechados e com dado desde o começo. Cada linha é um turno na data local, então os três sites ficam comparáveis.
OEE_HISTORICO = f"""WITH t AS (SELECT * FROM turno WHERE fim_utc <= {AGORA} AND inicio_utc >= {AGORA} - interval '7 days'
           AND inicio_utc >= (SELECT min(ts) FROM contagem)),
k AS ({_CONTA}), f AS ({_FATORES})
SELECT to_char(dia_local, 'DD/MM') AS "Dia", turno AS "Turno",
       max(oee) FILTER (WHERE site = 'sao-paulo') AS "São Paulo", max(oee) FILTER (WHERE site = 'irlanda') AS "Irlanda",
       max(oee) FILTER (WHERE site = 'mexico') AS "México"
FROM (SELECT f.*, round(100 * d * p * q, 1) AS oee FROM f) x
GROUP BY dia_local, turno ORDER BY dia_local DESC, min(ordem) DESC"""

ALARMES = "\nUNION ALL\n".join(
    f"SELECT '{nome}' AS \"Site\", a.* FROM (\n{sup.ALARMES.replace('$site', site)}\n) a" for site, nome in SITES.items())
