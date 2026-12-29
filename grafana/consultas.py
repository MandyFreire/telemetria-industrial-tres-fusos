"""Consultas SQL do dashboard. Uma fonte só: o gerador do dashboard e os testes usam estas mesmas strings.

$__timeFilter(ts) é a macro do Grafana para o intervalo de tempo escolhido na tela.
"""
SITES = {"sao-paulo": "São Paulo", "irlanda": "Irlanda", "mexico": "México"}

ESTADO_AGORA = """SELECT ts AS time, valor AS value FROM telemetria
WHERE site = '{site}' AND sinal = 'estado' AND $__timeFilter(ts)
ORDER BY ts DESC LIMIT 1"""

ESTADO_LINHA_DO_TEMPO = """SELECT ts AS time, CASE site WHEN 'sao-paulo' THEN 'São Paulo' WHEN 'irlanda' THEN 'Irlanda' ELSE 'México' END AS metric, valor AS value
FROM telemetria WHERE sinal = 'estado' AND $__timeFilter(ts) ORDER BY 1"""

VELOCIDADE = """SELECT ts AS time, CASE site WHEN 'sao-paulo' THEN 'São Paulo' WHEN 'irlanda' THEN 'Irlanda' ELSE 'México' END AS metric, valor AS value
FROM telemetria WHERE sinal = 'velocidade' AND $__timeFilter(ts) ORDER BY 1"""

MINUTOS_PARADO = """WITH e AS (
  SELECT site, ts, valor, lead(ts) OVER (PARTITION BY site ORDER BY ts) AS prox
  FROM telemetria WHERE sinal = 'estado' AND $__timeFilter(ts))
SELECT CASE site WHEN 'sao-paulo' THEN 'São Paulo' WHEN 'irlanda' THEN 'Irlanda' ELSE 'México' END AS "Site",
       round((sum(EXTRACT(EPOCH FROM (prox - ts))) FILTER (WHERE valor = 0) / 60)::numeric, 1) AS "Minutos parado",
       min(ts) FILTER (WHERE valor = 0) AS "Primeira parada (UTC)"
FROM e GROUP BY site ORDER BY site"""

CAIXAS = """SELECT CASE site WHEN 'sao-paulo' THEN 'São Paulo' WHEN 'irlanda' THEN 'Irlanda' ELSE 'México' END AS "Site",
       (max(valor) - min(valor))::int AS "Caixas na janela"
FROM telemetria WHERE sinal = 'caixas_total' AND $__timeFilter(ts) GROUP BY site ORDER BY site"""

QUALIDADE = """SELECT CASE site WHEN 'sao-paulo' THEN 'São Paulo' WHEN 'irlanda' THEN 'Irlanda' ELSE 'México' END AS "Site",
       qualidade AS "Qualidade", origem AS "Origem do carimbo de tempo", count(*) AS "Amostras"
FROM telemetria WHERE $__timeFilter(ts) GROUP BY 1, 2, 3 ORDER BY 1, 2"""
