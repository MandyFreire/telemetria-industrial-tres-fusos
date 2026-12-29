-- Painel do supervisor do turno. Tudo guardado em UTC; turno e meta são calculados na hora local de cada site.
CREATE TABLE IF NOT EXISTS site_config (
    site text PRIMARY KEY, nome text NOT NULL, tz text NOT NULL, meta_caixas_h integer NOT NULL);
CREATE TABLE IF NOT EXISTS turno_config (
    turno text PRIMARY KEY, inicio time NOT NULL, fim time NOT NULL);
CREATE TABLE IF NOT EXISTS contagem (
    site text NOT NULL REFERENCES site_config, ts timestamptz NOT NULL,
    lidas integer NOT NULL, no_read integer NOT NULL, desvio_falho integer NOT NULL,
    rampa_cheia integer NOT NULL, rodando_s integer NOT NULL,
    qualidade text NOT NULL, origem text NOT NULL, PRIMARY KEY (site, ts));
CREATE TABLE IF NOT EXISTS parada (
    site text NOT NULL REFERENCES site_config, inicio timestamptz NOT NULL, fim timestamptz NOT NULL,
    causa text NOT NULL, origem text NOT NULL, PRIMARY KEY (site, inicio), CHECK (fim > inicio));

-- Exemplo ilustrativo: metas e turnos inventados para o estudo
INSERT INTO site_config VALUES
  ('sao-paulo', 'São Paulo', 'America/Sao_Paulo', 5200),
  ('irlanda', 'Irlanda', 'Europe/Dublin', 4200),
  ('mexico', 'México', 'America/Mexico_City', 6250)
ON CONFLICT (site) DO NOTHING;
INSERT INTO turno_config VALUES ('Manhã', '06:00', '14:00'), ('Tarde', '14:00', '22:00'), ('Noite', '22:00', '06:00')
ON CONFLICT (turno) DO NOTHING;

-- Cada turno de cada dia, com início e fim convertidos da hora local para UTC.
-- A duração real sai da diferença em UTC: 9 h na noite em que acaba o horário de verão, 7 h na noite em que começa.
CREATE OR REPLACE VIEW turno AS
SELECT s.site, s.nome, s.tz, s.meta_caixas_h, t.turno, d::date AS dia_local,
       (d::date + t.inicio) AT TIME ZONE s.tz AS inicio_utc,
       (d::date + t.fim + CASE WHEN t.fim <= t.inicio THEN interval '1 day' ELSE interval '0' END) AT TIME ZONE s.tz AS fim_utc
FROM site_config s CROSS JOIN turno_config t
CROSS JOIN generate_series(date '2027-01-01', date '2027-12-31', interval '1 day') d;
