"""Consultas do painel do supervisor do turno.

$site é a variável do painel (o site do supervisor). $__timeTo() é o fim do intervalo escolhido no Grafana,
usado como "agora". O Grafana entrega esse valor como texto, por isso o ::timestamptz em cada uso. Assim o mesmo painel serve para operar ao vivo e para rever um turno passado.
"""

TURNO_ATUAL = """WITH t AS (SELECT * FROM turno WHERE site = '$site' AND inicio_utc <= $__timeTo()::timestamptz AND fim_utc > $__timeTo()::timestamptz),
c AS (SELECT coalesce(sum(lidas + no_read), 0) AS caixas FROM contagem, t
      WHERE contagem.site = t.site AND ts >= t.inicio_utc AND ts < $__timeTo()::timestamptz),
p AS (SELECT coalesce(sum(EXTRACT(EPOCH FROM (least(fim, $__timeTo()::timestamptz) - greatest(inicio, t.inicio_utc)))) / 60, 0) AS minutos
      FROM parada, t WHERE parada.site = t.site AND fim > t.inicio_utc AND inicio < $__timeTo()::timestamptz)
SELECT t.turno || ', ' || to_char(t.inicio_utc AT TIME ZONE t.tz, 'DD/MM HH24:MI') || ' até ' || to_char(t.fim_utc AT TIME ZONE t.tz, 'DD/MM HH24:MI') AS "Turno (hora local)",
       round((EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600)::numeric, 1) AS "Duração real (h)",
       c.caixas AS "Caixas no turno",
       round((100 * c.caixas / nullif(t.meta_caixas_h * EXTRACT(EPOCH FROM ($__timeTo()::timestamptz - t.inicio_utc)) / 3600, 0))::numeric) AS "% da meta até agora",
       round((c.caixas / nullif(EXTRACT(EPOCH FROM ($__timeTo()::timestamptz - t.inicio_utc)) / 3600, 0) * EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600)::numeric) AS "Projeção no fim do turno",
       round((t.meta_caixas_h * EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600)::numeric) AS "Meta do turno",
       round(p.minutos::numeric) AS "Minutos parado no turno"
FROM t, c, p"""

CAIXAS_POR_HORA = """SELECT date_trunc('hour', ts) AS time, sum(lidas + no_read) AS "Caixas por hora", max(s.meta_caixas_h) AS "Meta por hora"
FROM contagem JOIN site_config s USING (site)
WHERE site = '$site' AND ts >= date_trunc('hour', $__timeTo()::timestamptz) - interval '24 hours' AND ts < date_trunc('hour', $__timeTo()::timestamptz)
GROUP BY 1 ORDER BY 1"""

PARADAS_POR_CAUSA = """WITH t AS (SELECT * FROM turno WHERE site = '$site' AND inicio_utc <= $__timeTo()::timestamptz AND fim_utc > $__timeTo()::timestamptz)
SELECT causa AS "Causa",
       round((sum(EXTRACT(EPOCH FROM (least(fim, $__timeTo()::timestamptz) - greatest(inicio, t.inicio_utc)))) / 60)::numeric, 1) AS "Minutos perdidos",
       count(*) AS "Ocorrências"
FROM parada, t WHERE parada.site = t.site AND fim > t.inicio_utc AND inicio < $__timeTo()::timestamptz
GROUP BY causa ORDER BY 2 DESC"""

PARADAS_LISTA = """WITH t AS (SELECT * FROM turno WHERE site = '$site' AND inicio_utc <= $__timeTo()::timestamptz AND fim_utc > $__timeTo()::timestamptz)
SELECT to_char(inicio AT TIME ZONE t.tz, 'DD/MM HH24:MI') AS "Início (local)",
       CASE WHEN fim > $__timeTo()::timestamptz THEN 'em andamento' ELSE to_char(fim AT TIME ZONE t.tz, 'HH24:MI') END AS "Fim (local)",
       round((EXTRACT(EPOCH FROM (least(fim, $__timeTo()::timestamptz) - inicio)) / 60)::numeric) AS "Minutos",
       causa AS "Causa"
FROM parada, t WHERE parada.site = t.site AND fim > t.inicio_utc AND inicio < $__timeTo()::timestamptz
ORDER BY inicio DESC"""

QUALIDADE_DA_SEPARACAO = """SELECT date_trunc('hour', ts) + floor(EXTRACT(MINUTE FROM ts) / 15) * interval '15 minutes' AS time,
       round((100.0 * sum(no_read) / nullif(sum(lidas + no_read), 0))::numeric, 2) AS "No-read %",
       round((100.0 * sum(desvio_falho) / nullif(sum(lidas + no_read), 0))::numeric, 2) AS "Desvio não executado %"
FROM contagem WHERE site = '$site' AND ts >= $__timeTo()::timestamptz - interval '24 hours' AND ts < $__timeTo()::timestamptz
GROUP BY 1 ORDER BY 1"""

ALARMES = """WITH s AS (SELECT * FROM site_config WHERE site = '$site')
SELECT 'Sorter parado' AS "Alarme",
       causa || ' há ' || round(EXTRACT(EPOCH FROM ($__timeTo()::timestamptz - inicio)) / 60) || ' min' AS "Detalhe",
       to_char(inicio AT TIME ZONE s.tz, 'DD/MM HH24:MI') AS "Desde (local)"
FROM parada, s WHERE parada.site = s.site AND inicio <= $__timeTo()::timestamptz - interval '2 minutes' AND fim > $__timeTo()::timestamptz
  AND causa <> 'Parada planejada'
UNION ALL
SELECT 'No-read acima de 1 %', round((100.0 * sum(no_read) / nullif(sum(lidas + no_read), 0))::numeric, 2) || ' % na última hora',
       to_char(($__timeTo()::timestamptz - interval '1 hour') AT TIME ZONE max(s.tz), 'DD/MM HH24:MI')
FROM contagem, s WHERE contagem.site = s.site AND ts >= $__timeTo()::timestamptz - interval '1 hour' AND ts < $__timeTo()::timestamptz
HAVING 100.0 * sum(no_read) / nullif(sum(lidas + no_read), 0) > 1
UNION ALL
SELECT 'Dado atrasado', 'último dado há ' || round(EXTRACT(EPOCH FROM ($__timeTo()::timestamptz - max(ts))) / 60) || ' min',
       to_char(max(ts) AT TIME ZONE max(s.tz), 'DD/MM HH24:MI')
FROM contagem, s WHERE contagem.site = s.site AND ts <= $__timeTo()::timestamptz
HAVING max(ts) < $__timeTo()::timestamptz - interval '3 minutes'"""

HISTORICO_TURNOS = """WITH t AS (SELECT * FROM turno WHERE site = '$site' AND fim_utc <= $__timeTo()::timestamptz AND inicio_utc >= $__timeTo()::timestamptz - interval '7 days'),
c AS (SELECT t.inicio_utc, sum(lidas + no_read) AS caixas FROM t JOIN contagem k ON k.site = t.site AND k.ts >= t.inicio_utc AND k.ts < t.fim_utc GROUP BY 1),
p AS (SELECT t.inicio_utc, sum(EXTRACT(EPOCH FROM (least(fim, t.fim_utc) - greatest(inicio, t.inicio_utc)))) / 60 AS minutos,
             (array_agg(causa ORDER BY (least(fim, t.fim_utc) - greatest(inicio, t.inicio_utc)) DESC))[1] AS principal
      FROM t JOIN parada x ON x.site = t.site AND x.fim > t.inicio_utc AND x.inicio < t.fim_utc GROUP BY 1)
SELECT to_char(t.dia_local, 'DD/MM') AS "Dia", t.turno AS "Turno",
       round((EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600)::numeric, 1) AS "Horas",
       c.caixas AS "Caixas", round((t.meta_caixas_h * EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600)::numeric) AS "Meta",
       round((100.0 * c.caixas / (t.meta_caixas_h * EXTRACT(EPOCH FROM (t.fim_utc - t.inicio_utc)) / 3600))::numeric) AS "% da meta",
       round(coalesce(p.minutos, 0)::numeric) AS "Min parado", coalesce(p.principal, '') AS "Maior causa"
FROM t JOIN c USING (inicio_utc) LEFT JOIN p USING (inicio_utc)
ORDER BY t.inicio_utc DESC"""

SAUDE_DO_DADO = """WITH t AS (SELECT * FROM turno WHERE site = '$site' AND inicio_utc <= $__timeTo()::timestamptz AND fim_utc > $__timeTo()::timestamptz)
SELECT to_char(max(ts) AT TIME ZONE max(t.tz), 'DD/MM HH24:MI') AS "Último minuto recebido (local)",
       round((100.0 * count(*) FILTER (WHERE qualidade <> 'GOOD') / count(*))::numeric, 1) AS "% incerto no turno",
       max(origem) AS "Origem do carimbo de tempo"
FROM contagem, t WHERE contagem.site = t.site AND ts >= t.inicio_utc AND ts < $__timeTo()::timestamptz"""
