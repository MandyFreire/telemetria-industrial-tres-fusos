-- Tudo guardado em UTC. timestamptz guarda o instante; a hora local é problema de quem olha.
CREATE TABLE IF NOT EXISTS telemetria (
    tag        text        NOT NULL,
    site       text        NOT NULL,
    sinal      text        NOT NULL,
    ts         timestamptz NOT NULL,
    valor      double precision NOT NULL,
    unidade    text        NOT NULL,
    qualidade  text        NOT NULL CHECK (qualidade IN ('GOOD', 'UNCERTAIN', 'BAD')),
    origem     text        NOT NULL,
    PRIMARY KEY (tag, ts)          -- a mesma chave do historiador, a duplicata não entra nem no banco
);
CREATE INDEX IF NOT EXISTS telemetria_site_sinal_ts ON telemetria (site, sinal, ts);
