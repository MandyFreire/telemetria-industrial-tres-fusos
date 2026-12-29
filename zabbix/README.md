# Telemetria tres fusos, template do Zabbix

## Visão geral

Vigia a cadeia que traz os dados de três sorters: CLP por Modbus, broker MQTT, borda com guarda e reenvio, pasta de FTP e o banco. Não vigia a operação. Sorter parado é assunto do supervisor, no Grafana.

A maior parte dos itens sai de uma leitura só, a da sonda de saúde (`telemetria/sonda.py`). O CLP e o broker são lidos direto pelo agent 2, sem passar pelos gateways, para que um defeito no gateway não esconda outro.

## Requisitos

- Zabbix 7.0. Testado na 7.0 em contêiner, com PostgreSQL.
- Zabbix agent 2 com os plugins Modbus e MQTT, que já vêm nele.
- A sonda respondendo em `{$SONDA.URL}`.

## Instalação

Com o compose do projeto no ar:

```
python zabbix/configurar.py http://localhost:8081 Admin zabbix
python zabbix/notificar.py http://localhost:8081 Admin zabbix
```

O primeiro importa o template e cria o host. O segundo liga os avisos por e-mail. Os dois podem rodar de novo.

Num Zabbix que você já tem: importe `template_telemetria_tres_fusos.yaml`, ligue o template a um host com o mesmo nome do agent 2 e ajuste as macros de endereço no host.

## Macros

<!-- macros -->
| Macro | Descrição | Padrão |
| --- | --- | --- |
| `{$SONDA.URL}` | Endpoint da sonda de saúde | `http://sonda:8088/saude` |
| `{$CLP.SP.ENDERECO}` | CLP de São Paulo, host:porta Modbus TCP | `simulador:5020` |
| `{$BROKER.IE}` | Broker MQTT da Irlanda, host:porta | `simulador:1883` |
| `{$ATRASO.MAX}` | Atraso máximo do dado, em segundos | `180` |
| `{$FILA.MAX}` | Mensagens guardadas na borda antes de alarmar | `100` |
| `{$FTP.IDADE.MAX}` | Idade máxima do último arquivo do México, em segundos | `180` |
| `{$DIVERGENCIA.MAX}` | Diferença máxima de velocidade entre CLP e gateway, em m/s | `0.1` |
<!-- fim -->

## Itens

<!-- itens -->
| Item | Tipo | Chave |
| --- | --- | --- |
| Sonda de saúde da telemetria | HTTP agent | `tres_fusos.sonda` |
| São Paulo, atraso do último dado | Dependente | `tres_fusos.atraso[sao-paulo]` |
| Irlanda, atraso do último dado | Dependente | `tres_fusos.atraso[irlanda]` |
| México, atraso do último dado | Dependente | `tres_fusos.atraso[mexico]` |
| São Paulo, dado congelado (1 congelado, 0 normal) | Dependente | `tres_fusos.congelado[sao-paulo]` |
| Irlanda, dado congelado (1 congelado, 0 normal) | Dependente | `tres_fusos.congelado[irlanda]` |
| México, dado congelado (1 congelado, 0 normal) | Dependente | `tres_fusos.congelado[mexico]` |
| Irlanda, link da borda (1 ok, 0 fora) | Dependente | `tres_fusos.ie.link` |
| Irlanda, mensagens guardadas na borda | Dependente | `tres_fusos.ie.fila` |
| México, idade do último arquivo CSV | Dependente | `tres_fusos.mx.ftp_idade` |
| São Paulo, velocidade gravada pelo gateway | Dependente | `tres_fusos.sp.vel_gateway` |
| São Paulo, parada sem carimbo do CLP (1 sem carimbo, 0 normal) | Dependente | `tres_fusos.sp.parada_sem_carimbo` |
| São Paulo, registradores 0 e 1 do CLP (Modbus direto) | Agent 2, checagem ativa | `modbus.get[tcp://{$CLP.SP.ENDERECO},1,3,0,2,uint16]` |
| São Paulo, velocidade lida direto no CLP | Dependente | `tres_fusos.sp.vel_clp` |
| Irlanda, mensagens do sorter no broker (MQTT) | Agent 2, checagem ativa | `mqtt.get["tcp://{$BROKER.IE}","irlanda/sorter01/telemetria"]` |
| Irlanda, número de sequência da última mensagem | Dependente | `tres_fusos.ie.seq` |
<!-- fim -->

## Gatilhos

O que fazer em cada um está em [ALARMES.md](../ALARMES.md). O e-mail leva o link da ficha.

<!-- gatilhos -->
| Gatilho | Severidade | Expressão | Fica quieto se já abriu |
| --- | --- | --- | --- |
| Sonda de saúde sem resposta | Alta | `nodata(/Telemetria tres fusos/tres_fusos.sonda,3m)=1` | - |
| São Paulo, dado atrasado há mais de {$ATRASO.MAX} s | Aviso | `min(/Telemetria tres fusos/tres_fusos.atraso[sao-paulo],2m)>{$ATRASO.MAX}` | São Paulo, CLP sem resposta por Modbus |
| Irlanda, dado atrasado há mais de {$ATRASO.MAX} s | Aviso | `min(/Telemetria tres fusos/tres_fusos.atraso[irlanda],2m)>{$ATRASO.MAX}` | Irlanda, link da borda fora do ar; Irlanda, nenhuma mensagem no broker há 2 min |
| México, dado atrasado há mais de {$ATRASO.MAX} s | Aviso | `min(/Telemetria tres fusos/tres_fusos.atraso[mexico],2m)>{$ATRASO.MAX}` | México, nenhum arquivo novo há mais de {$FTP.IDADE.MAX} s |
| São Paulo, dado congelado, chega com hora nova mas o valor não muda | Média | `last(/Telemetria tres fusos/tres_fusos.congelado[sao-paulo])=1` | - |
| Irlanda, dado congelado, chega com hora nova mas o valor não muda | Média | `last(/Telemetria tres fusos/tres_fusos.congelado[irlanda])=1` | - |
| México, dado congelado, chega com hora nova mas o valor não muda | Média | `last(/Telemetria tres fusos/tres_fusos.congelado[mexico])=1` | - |
| Irlanda, link da borda fora do ar | Aviso | `max(/Telemetria tres fusos/tres_fusos.ie.link,1m)=0` | - |
| Irlanda, fila da borda acima de {$FILA.MAX} | Aviso | `last(/Telemetria tres fusos/tres_fusos.ie.fila)>{$FILA.MAX}` | - |
| México, nenhum arquivo novo há mais de {$FTP.IDADE.MAX} s | Aviso | `last(/Telemetria tres fusos/tres_fusos.mx.ftp_idade)>{$FTP.IDADE.MAX}` | - |
| São Paulo, sorter parado sem o CLP carimbar a parada | Média | `last(/Telemetria tres fusos/tres_fusos.sp.parada_sem_carimbo)=1` | - |
| São Paulo, CLP sem resposta por Modbus | Aviso | `nodata(/Telemetria tres fusos/modbus.get[tcp://{$CLP.SP.ENDERECO},1,3,0,2,uint16],2m)=1` | - |
| Irlanda, nenhuma mensagem no broker há 2 min | Aviso | `nodata(/Telemetria tres fusos/mqtt.get["tcp://{$BROKER.IE}","irlanda/sorter01/telemetria"],2m)=1` | Irlanda, link da borda fora do ar |
| São Paulo, gateway e CLP discordam da velocidade | Média | `min(/Telemetria tres fusos/tres_fusos.sp.vel_clp,5m)-max(/Telemetria tres fusos/tres_fusos.sp.vel_gateway,5m)>{$DIVERGENCIA.MAX} or min(/Telemetria tres fusos/tres_fusos.sp.vel_gateway,5m)-max(/Telemetria tres fusos/tres_fusos.sp.vel_clp,5m)>{$DIVERGENCIA.MAX}` | - |
<!-- fim -->

## Etiquetas

| Etiqueta | Onde | Valores |
|---|---|---|
| `class`, `target` | Template | `ot`, `telemetria-tres-fusos` |
| `component` | Item | `sonda`, `gateway`, `clp`, `broker`, `borda`, `ftp` |
| `site` | Item | `sao-paulo`, `irlanda`, `mexico` |
| `scope` | Gatilho | `availability`, `performance`, `capacity` |

Os nomes das etiquetas seguem os dos templates oficiais, em inglês, para que filtros e ações que já existem funcionem.

## Problemas conhecidos

- Se o México nunca entregou um arquivo, a idade é -1 e o alarme de arquivo não abre.
- O dado congelado não é detectado com o sorter parado.

## Mudar o template

Não edite o YAML. Mude `alarmes.py` (severidade, causa, ação) ou `gerar_template.py` (itens, expressões) e rode `python zabbix/gerar_template.py`. As tabelas desta página e de ALARMES.md são refeitas junto.
