-- OEE do sorter = Disponibilidade x Desempenho x Qualidade. A conta está explicada em ARQUITETURA.md.
-- Capacidade nominal inventada para o estudo, igual à taxa do simulador (telemetria/operacao.py, TAXA x 3600).
CREATE TABLE IF NOT EXISTS oee_config (
    site text PRIMARY KEY REFERENCES site_config, caixas_h_nominal integer NOT NULL CHECK (caixas_h_nominal > 0));
INSERT INTO oee_config VALUES ('sao-paulo', 5400), ('irlanda', 4320), ('mexico', 6480)
ON CONFLICT (site) DO NOTHING;

-- Um minuto por linha. Parada planejada sai do tempo planejado, então não derruba a disponibilidade.
CREATE OR REPLACE VIEW minuto_oee AS
SELECT c.site, c.ts, c.lidas + c.no_read AS total, c.lidas - c.desvio_falho AS boas, c.rodando_s,
       EXISTS (SELECT 1 FROM parada p WHERE p.site = c.site AND p.causa = 'Parada planejada'
               AND c.ts >= p.inicio AND c.ts < p.fim) AS planejada
FROM contagem c;
